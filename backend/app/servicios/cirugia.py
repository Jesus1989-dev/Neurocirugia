"""Cirugía de principio a fin: solicitud, acuse, surtido, uso, conciliación y cédula de validación."""
from datetime import datetime
from ..bd import ErrorNegocio
from ..config import ZONA
from .almacen import ServicioAlmacen


class ServicioCirugia(ServicioAlmacen):
    def _solicitud(self, id_: int) -> dict:
        s = self.bd.exigir("SELECT * FROM solicitud WHERE id = %s FOR UPDATE", id_, que="Solicitud")
        self.actor.exigir_unidad(s["unidad_id"])
        return s

    def registrar_paciente(self, d: dict) -> dict:
        self.actor.exigir("cirugia.solicitar"); self.actor.exigir_unidad(d["unidad_id"])
        if d["fecha_nacimiento"] > datetime.now(ZONA).date():
            raise ErrorNegocio("La fecha de nacimiento no puede ser futura", 422)
        if self.bd.uno("SELECT 1 FROM paciente WHERE unidad_id = %s AND expediente = %s", d["unidad_id"], d["expediente"]):
            raise ErrorNegocio(f"El expediente {d['expediente']} ya existe en esta unidad. Búscalo en la lista")
        p = self.bd.uno(
                        "INSERT INTO paciente (unidad_id, expediente, curp, nombre, apellido_paterno, apellido_materno, fecha_nacimiento, sexo) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id, expediente",
                        *(d[k] for k in ("unidad_id", "expediente", "curp", "nombre", "apellido_paterno", "apellido_materno", "fecha_nacimiento", "sexo")))
        self.actor.auditar(self.bd, "Registró paciente", "paciente", p["id"], p["expediente"], d["unidad_id"])
        return p

    def crear(self, d: dict, bienes: list[dict]) -> dict:
        self.actor.exigir("cirugia.solicitar"); self.actor.exigir_unidad(d["unidad_id"])
        pac = self.bd.exigir("SELECT unidad_id FROM paciente WHERE id = %s", d["paciente_id"], que="Paciente")
        if pac["unidad_id"] != d["unidad_id"]:
            raise ErrorNegocio("El paciente pertenece a otra unidad", 422)
        if not self.bd.uno("""SELECT 1 FROM procedimiento p JOIN procedimiento_unidad pu ON pu.procedimiento_id = p.id
                              WHERE p.id = %s AND pu.unidad_id = %s AND p.activo""", d["procedimiento_id"], d["unidad_id"]):
            raise ErrorNegocio("Ese procedimiento no está licitado para esta unidad", 422)
        if d["tipo"] == "PROGRAMADA" and d["fecha_cirugia"] < datetime.now(ZONA):
            raise ErrorNegocio("La fecha de una cirugía programada debe ser futura", 422)
        if not bienes:
            raise ErrorNegocio("La solicitud necesita al menos un insumo o equipo", 422)
        folio = self.bd.folio("CIR")
        s = self.bd.uno("""INSERT INTO solicitud (folio, tipo, estado, unidad_id, paciente_id, procedimiento_id, medico_id, diagnostico_clave, diagnostico,
                             primera_vez, fecha_cirugia, sala, notas, creado_por) VALUES (%s,%s,'SIN_STOCK',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                        folio, d["tipo"], d["unidad_id"], d["paciente_id"], d["procedimiento_id"], self.actor.id, d.get("diagnostico_clave"), d["diagnostico"],
                        d["primera_vez"], d["fecha_cirugia"], d.get("sala"), d.get("notas"), self.actor.id)
        paquete = {f["bien_id"] for f in self.bd.todos("SELECT bien_id FROM paquete_bien WHERE procedimiento_id = %s", d["procedimiento_id"])}
        for b in bienes:
            if not self.bd.uno("SELECT 1 FROM bien b JOIN unidad u ON u.partida_id = b.partida_id WHERE b.id = %s AND u.id = %s AND b.activo", b["bien_id"], d["unidad_id"]):
                raise ErrorNegocio("Hay un renglón que no pertenece a la partida de esta unidad", 422)
            self.bd.ejecutar("INSERT INTO solicitud_bien (solicitud_id, bien_id, origen, cantidad) VALUES (%s,%s,%s,%s)",
                             s["id"], b["bien_id"], "PAQUETE" if b["bien_id"] in paquete else "ADICIONAL", b["cantidad"])
        self.actor.auditar(self.bd, "Solicitó cirugía", "solicitud", s["id"], folio, s["unidad_id"], tipo=d["tipo"])
        faltantes = self._apartar(s)
        return {"id": s["id"], "folio": folio, "estado": s["estado"], "faltantes": faltantes}

    def _apartar(self, s: dict) -> list[dict]:
        """Programada: todo o nada. Urgencia: aparta lo que hay, sigue adelante y deja una incidencia automática."""
        urg, faltan = s["tipo"] == "URGENCIA", []
        for b in self.bd.todos("""SELECT sb.bien_id, sb.cantidad, b.nombre FROM solicitud_bien sb JOIN bien b ON b.id = sb.bien_id
                                  WHERE sb.solicitud_id = %s AND b.tipo = 'INSUMO' ORDER BY sb.bien_id""", s["id"]):
            tiene = self.bd.valor("SELECT count(*) FROM pieza WHERE solicitud_id = %s AND bien_id = %s AND estado = 'RESERVADA'", s["id"], b["bien_id"])
            n = self.reservar(s["unidad_id"], b["bien_id"], b["cantidad"] - tiene, s["id"], s["folio"], s["fecha_cirugia"].date(), urg) + tiene
            if n < b["cantidad"]:
                faltan.append({"bien_id": b["bien_id"], "nombre": b["nombre"], "solicitado": b["cantidad"], "disponible": n, "falta": b["cantidad"] - n})
        if faltan and not urg:
            self._liberar(s)
            return faltan
        if faltan:
            self.registrar_incidencia(s["unidad_id"], "FALTANTE", "Urgencia con faltante: " + "; ".join(f"{f['nombre']} (faltan {f['falta']})" for f in faltan), s["id"], True)
        self.transicion("solicitud", s, "POR_ACUSAR")
        return faltan

    def registrar_incidencia(self, unidad_id: int, tipo: str, texto: str, solicitud_id: int | None = None, automatica: bool = False) -> str:
        folio = self.bd.folio("INC")
        i = self.bd.valor("""INSERT INTO incidencia (folio, unidad_id, semana, tipo, descripcion, automatica, solicitud_id, reporto)
                             VALUES (%s,%s,date_trunc('week', now())::date,%s,%s,%s,%s,%s) RETURNING id""", folio, unidad_id, tipo, texto, automatica, solicitud_id, self.actor.id)
        self.actor.auditar(self.bd, "Registró incidencia", "incidencia", i, folio, unidad_id, tipo=tipo)
        return folio

    def _liberar(self, s: dict) -> None:
        ids = [f["id"] for f in self.bd.todos("SELECT id FROM pieza WHERE solicitud_id = %s AND estado = 'RESERVADA'", s["id"])]
        self.cambiar_piezas(ids, "DISPONIBLE", "LIBERACION", s["folio"], None)

    def reintentar(self, id_: int) -> dict:
        self.actor.exigir("cirugia.solicitar")
        s = self._solicitud(id_)
        if s["estado"] != "SIN_STOCK":
            raise ErrorNegocio("Esta solicitud ya tiene su material apartado")
        return {"faltantes": self._apartar(s), "estado": s["estado"]}

    def cancelar(self, id_: int, motivo: str) -> None:
        s = self._solicitud(id_)
        if self.bd.valor("SELECT count(*) FROM pieza WHERE solicitud_id = %s AND estado = 'EN_SALA'", id_):
            raise ErrorNegocio("Ya hay material en sala. Regrésalo al almacén antes de cancelar")
        self.transicion("solicitud", s, "CANCELADA")
        self.bd.ejecutar("UPDATE solicitud SET motivo_cancelacion = %s WHERE id = %s", motivo, id_)
        self._liberar(s)

    def autorizar_equipo(self, id_: int, bien_id: int) -> None:
        self.actor.exigir("equipo_llamado.autorizar")
        s = self._solicitud(id_)
        if s["estado"] in ("CON_CEDULA", "CANCELADA"):
            raise ErrorNegocio("La solicitud ya está cerrada")
        n = self.bd.ejecutar("""UPDATE solicitud_bien sb SET autorizado_por = %s, autorizado_en = now() FROM bien b
                                WHERE b.id = sb.bien_id AND b.requiere_autorizacion AND sb.solicitud_id = %s AND sb.bien_id = %s AND sb.autorizado_por IS NULL""", self.actor.id, id_, bien_id)
        if not n:
            raise ErrorNegocio("Este equipo no requiere autorización o ya la tiene")
        self.actor.auditar(self.bd, "Autorizó equipo a llamado", "solicitud", id_, s["folio"], s["unidad_id"], bien_id=bien_id)

    def acusar(self, id_: int) -> None:
        s = self._solicitud(id_)
        pend = self.bd.todos("""SELECT b.nombre FROM solicitud_bien sb JOIN bien b ON b.id = sb.bien_id
                                WHERE sb.solicitud_id = %s AND b.requiere_autorizacion AND sb.autorizado_por IS NULL""", id_)
        if pend and s["tipo"] == "PROGRAMADA":
            raise ErrorNegocio("Falta que el supervisor autorice: " + ", ".join(p["nombre"] for p in pend))
        self.transicion("solicitud", s, "PROGRAMADA")
        self.bd.ejecutar("UPDATE solicitud SET tecnico_id = %s, acuse_en = now() WHERE id = %s", self.actor.id, id_)

    # ── Sala ──
    def surtir(self, id_: int, codigos: list[str]) -> dict:
        """Escaneo hacia la sala. Durante la cirugía acepta insumos extra y los agrega como transoperatorios."""
        self.actor.exigir("cirugia.surtir")
        s = self._solicitud(id_)
        if s["estado"] not in ("PROGRAMADA", "EN_CIRUGIA"):
            raise ErrorNegocio("Solo se surte material después del acuse y antes de terminar la cirugía")
        res = []
        for c in dict.fromkeys(codigos):
            p = self.buscar_codigo(c, s["unidad_id"])
            if p["estado"] == "RESERVADA" and p["solicitud_id"] == id_:
                nota = None
            elif p["estado"] == "DISPONIBLE":
                if p["caducidad"] and p["caducidad"] <= datetime.now(ZONA).date():
                    raise ErrorNegocio(f"La pieza {p['codigo']} está caducada")
                apartada = self.bd.uno("""SELECT p.id, p.caducidad FROM pieza p WHERE solicitud_id = %s AND bien_id = %s AND estado = 'RESERVADA'
                                           ORDER BY p.caducidad DESC NULLS FIRST, p.id DESC LIMIT 1""", id_, p["bien_id"])
                sb = self.bd.uno("SELECT cantidad FROM solicitud_bien WHERE solicitud_id = %s AND bien_id = %s", id_, p["bien_id"])
                en_sala = self.bd.valor("SELECT count(*) FROM pieza WHERE solicitud_id = %s AND bien_id = %s AND estado = 'EN_SALA'", id_, p["bien_id"])
                if apartada:                                     # cambio físico por otra pieza del mismo insumo
                    if apartada["caducidad"] and (p["caducidad"] is None or p["caducidad"] > apartada["caducidad"]):
                        raise ErrorNegocio(f"{p['nombre']}: usa primero una pieza apartada, caduca antes que {p['codigo']}")
                    self.cambiar_piezas([apartada["id"]], "DISPONIBLE", "LIBERACION", s["folio"], None, "Sustituida por " + p["codigo"]); nota = "Sustituye pieza apartada"
                elif sb and en_sala < sb["cantidad"]:
                    nota = "Completa faltante"
                elif s["estado"] == "EN_CIRUGIA":
                    self.bd.ejecutar("""INSERT INTO solicitud_bien (solicitud_id, bien_id, origen, cantidad) VALUES (%s,%s,'TRANSOPERATORIO',1)
                                        ON CONFLICT (solicitud_id, bien_id) DO UPDATE SET cantidad = solicitud_bien.cantidad + 1""", id_, p["bien_id"])
                    nota = "Agregada durante la cirugía"
                else:
                    raise ErrorNegocio(f"{p['nombre']} no está en la solicitud o ya se surtió completo")
            else:
                raise ErrorNegocio(f"La pieza {p['codigo']} no se puede surtir: está {p['estado'].replace('_', ' ').lower()}")
            self.cambiar_piezas([p["id"]], "EN_SALA", "SALIDA_A_SALA", s["folio"], id_, nota)
            res.append({"codigo": p["codigo"], "nombre": p["nombre"], "nota": nota})
        return {"surtidas": res}

    def iniciar(self, id_: int) -> None:
        s = self._solicitud(id_)
        falta = self.bd.valor("SELECT count(*) FROM pieza WHERE solicitud_id = %s AND estado = 'RESERVADA'", id_)
        if falta and s["tipo"] == "PROGRAMADA":
            raise ErrorNegocio(f"Faltan {falta} piezas por surtir a la sala")
        self.transicion("solicitud", s, "EN_CIRUGIA")
        self.bd.ejecutar("UPDATE solicitud SET inicio_en = now() WHERE id = %s", id_)

    def terminar(self, id_: int) -> None:
        s = self._solicitud(id_)
        self.transicion("solicitud", s, "POR_CONCILIAR")
        self.bd.ejecutar("UPDATE solicitud SET fin_en = now() WHERE id = %s", id_)
        self._liberar(s)

    # ── Conciliación: cada pieza que entró a sala tiene un destino ──
    def conciliar(self, id_: int, piezas: list[dict], equipos: list[dict], series: list[int] = ()) -> dict:
        s = self._solicitud(id_)
        if s["estado"] != "POR_CONCILIAR":
            raise ErrorNegocio("La conciliación se hace al terminar la cirugía")
        en_sala = {p["codigo"]: p["id"] for p in self.bd.todos("SELECT id, codigo FROM pieza WHERE solicitud_id = %s AND estado = 'EN_SALA'", id_)}
        destino = {p["codigo"]: p for p in piezas}
        if set(destino) != set(en_sala):
            raise ErrorNegocio(f"Indica el destino de las {len(en_sala)} piezas que entraron a sala; hay {len(set(en_sala) - set(destino))} sin marcar", 422)
        MAPA = {"USADA": ("CONSUMIDA", "CONSUMO"), "CONTAMINADA": ("CONTAMINADA", "MERMA_EN_SALA"), "DEVUELTA": ("EN_DEVOLUCION", "DEVOLUCION_DECLARADA")}
        dev = 0
        for cod, x in destino.items():
            if x["destino"] == "CONTAMINADA" and not x.get("nota"):
                raise ErrorNegocio(f"Explica qué pasó con la pieza contaminada {cod}", 422)
            est, tipo = MAPA[x["destino"]]; dev += x["destino"] == "DEVUELTA"
            self.cambiar_piezas([en_sala[cod]], est, tipo, s["folio"], id_, x.get("nota"))
        usados = {e["bien_id"]: e["usado"] for e in equipos}
        for e in self.bd.todos("SELECT sb.bien_id, b.nombre FROM solicitud_bien sb JOIN bien b ON b.id = sb.bien_id WHERE solicitud_id = %s AND b.tipo <> 'INSUMO'", id_):
            if e["bien_id"] not in usados:
                raise ErrorNegocio(f"Indica si se usó: {e['nombre']}", 422)
            self.bd.ejecutar("UPDATE solicitud_bien SET usado = %s WHERE solicitud_id = %s AND bien_id = %s", usados[e["bien_id"]], id_, e["bien_id"])
        for e in set(series):
            if not self.bd.ejecutar("INSERT INTO solicitud_equipo SELECT %s, id FROM equipo WHERE id = %s AND unidad_id = %s AND serie IS NOT NULL", id_, e, s["unidad_id"]):
                raise ErrorNegocio("Uno de los equipos marcados no está instalado en esta unidad", 422)
        self.transicion("solicitud", s, "POR_DEVOLVER" if dev else "CONCILIADA")
        return {"estado": s["estado"], "por_devolver": dev}

    # ── Cédula de validación ──
    def renglones_cobrables(self, id_: int) -> list[dict]:
        """Se cobra lo usado: piezas consumidas, sets usados y equipos usados con autorización (Anexo Técnico, modalidades 1 a 3)."""
        return self.bd.todos("""
            SELECT b.id bien_id, b.clave, b.nombre, b.tipo, b.unidad_medida, b.precio_unitario, count(p.id)::int cantidad
              FROM pieza p JOIN bien b ON b.id = p.bien_id WHERE p.solicitud_id = %s AND p.estado = 'CONSUMIDA' GROUP BY b.id
            UNION ALL
            SELECT b.id, b.clave, b.nombre, b.tipo, b.unidad_medida, b.precio_unitario, sb.cantidad
              FROM solicitud_bien sb JOIN bien b ON b.id = sb.bien_id
             WHERE sb.solicitud_id = %s AND b.tipo <> 'INSUMO' AND sb.usado AND (NOT b.requiere_autorizacion OR sb.autorizado_por IS NOT NULL)
            ORDER BY clave""", id_, id_)

    def generar_cedula(self, id_: int) -> dict:
        s = self._solicitud(id_)
        self.transicion("solicitud", s, "CON_CEDULA")
        ren = self.renglones_cobrables(id_)
        if not ren:
            raise ErrorNegocio("No hay insumos ni equipos usados que cobrar en esta cirugía")
        sin = [r["clave"] for r in ren if r["precio_unitario"] is None]
        if sin:
            raise ErrorNegocio("Falta capturar el precio unitario de: " + ", ".join(sin))
        total = sum(r["cantidad"] * r["precio_unitario"] for r in ren)
        vigentes = self.bd.todos("""SELECT c.id FROM contrato c JOIN unidad u ON u.partida_id = c.partida_id WHERE u.id = %s AND c.activo
                                    AND %s BETWEEN c.fecha_inicio AND c.fecha_fin ORDER BY c.contrato_origen_id NULLS FIRST, c.id FOR UPDATE OF c""",
                                 s["unidad_id"], s["fecha_cirugia"].date())
        if not vigentes:
            raise ErrorNegocio("No hay contrato vigente para la partida en la fecha de la cirugía")
        # Primero el contrato original y, si ya no alcanza, su extensión.
        c = next((v for v in vigentes if self.bd.valor("SELECT disponible FROM v_presupuesto WHERE contrato_id = %s", v["id"]) >= total), None)
        if not c:
            raise ErrorNegocio(f"El importe de la cédula (${total:,.2f}) rebasa el presupuesto disponible del contrato")
        folio = self.bd.folio("CED")
        ced = self.bd.uno("INSERT INTO cedula (folio, solicitud_id, contrato_id, subtotal, genero) VALUES (%s,%s,%s,%s,%s) RETURNING id, folio, subtotal",
                          folio, id_, c["id"], total, self.actor.id)
        self.bd.muchos("INSERT INTO cedula_detalle VALUES (%s,%s,%s,%s,%s)",
                       [(ced["id"], r["bien_id"], r["cantidad"], r["precio_unitario"], r["cantidad"] * r["precio_unitario"]) for r in ren])
        return ced

    def _cedula(self, id_: int) -> dict:
        c = self.bd.exigir("SELECT c.*, s.unidad_id FROM cedula c JOIN solicitud s ON s.id = c.solicitud_id WHERE c.id = %s FOR UPDATE OF c", id_, que="Cédula")
        self.actor.exigir_unidad(c["unidad_id"])
        return c

    def firmar_cedula(self, id_: int) -> None:
        c = self._cedula(id_)
        if not self.bd.uno("SELECT 1 FROM documento WHERE entidad = 'cedula' AND entidad_id = %s AND tipo = 'CEDULA_FIRMADA' AND creado_en > coalesce(%s, '-infinity'::timestamptz)", id_, c["validada_en"]):
            raise ErrorNegocio("Sube primero la cédula escaneada con firmas y sello")
        self.transicion("cedula", c, "FIRMADA")

    def validar_cedula(self, id_: int, aprobar: bool, motivo: str | None) -> None:
        c = self._cedula(id_)
        if c["genero"] == self.actor.id:
            raise ErrorNegocio("Quien genera la cédula no puede validarla", 403)
        if not aprobar and not motivo:
            raise ErrorNegocio("Escribe qué hay que corregir", 422)
        self.transicion("cedula", c, "VALIDADA" if aprobar else "GENERADA")
        self.bd.ejecutar("UPDATE cedula SET valido = %s, validada_en = now(), motivo_rechazo = %s WHERE id = %s", self.actor.id if aprobar else None, motivo, id_)

    def corte_mensual(self, unidad_id: int, anio: int, mes: int, cfdi: str | None) -> dict:
        self.actor.exigir("factura.gestionar"); self.actor.exigir_unidad(unidad_id)
        ceds = self.bd.todos("""SELECT c.*, s.unidad_id FROM cedula c JOIN solicitud s ON s.id = c.solicitud_id WHERE s.unidad_id = %s AND c.estado = 'VALIDADA'
                                AND date_trunc('month', s.fecha_cirugia) = make_date(%s, %s, 1) FOR UPDATE OF c""", unidad_id, anio, mes)
        if not ceds:
            raise ErrorNegocio("No hay cédulas validadas en ese mes para esta unidad")
        folio = self.bd.folio("COR")
        k = self.bd.uno("INSERT INTO corte (folio, unidad_id, anio, mes, subtotal, cfdi_uuid, creado_por) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id, folio, subtotal",
                        folio, unidad_id, anio, mes, sum(c["subtotal"] for c in ceds), cfdi, self.actor.id)
        for c in ceds:
            self.transicion("cedula", c, "EN_CORTE"); self.bd.ejecutar("UPDATE cedula SET corte_id = %s WHERE id = %s", k["id"], c["id"])
        return k
