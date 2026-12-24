"""Abasto y almacén: requisición, compra, entrada con QR/RFID, PEPS y PCPS, devoluciones y traslados."""
import secrets
from datetime import date
from ..bd import ErrorNegocio
from .base import Servicio

ORDEN_PEPS = "p.caducidad ASC NULLS LAST, p.entrada_en ASC, p.id ASC"   # primero lo que caduca antes; luego lo que entró antes


class ServicioAlmacen(Servicio):
    # ── Requisición ──
    def crear_requisicion(self, unidad_id: int, renglones: list[dict], urgente: bool, notas: str | None) -> dict:
        self.actor.exigir("requisicion.crear"); self.actor.exigir_unidad(unidad_id)
        if not renglones:
            raise ErrorNegocio("Agrega al menos un insumo", 422)
        for r in renglones:
            b = self.bd.uno("""SELECT b.id, b.nombre, b.maximo_contrato, b.partida_id FROM bien b JOIN unidad u ON u.partida_id = b.partida_id
                               WHERE b.id = %s AND u.id = %s AND b.tipo = 'INSUMO' AND b.activo""", r["bien_id"], unidad_id)
            if not b:
                raise ErrorNegocio("Hay un insumo que no pertenece al catálogo licitado de esta partida", 422)
            if b["maximo_contrato"]:
                pedido = self._pedido_contrato(b["id"])
                if pedido + r["cantidad"] > b["maximo_contrato"]:
                    raise ErrorNegocio(f"{b['nombre']}: quedan {max(0, b['maximo_contrato'] - pedido)} de {b['maximo_contrato']} autorizados en el contrato")
        folio = self.bd.folio("REQ")
        q = self.bd.uno("INSERT INTO requisicion (folio, unidad_id, urgente, notas, solicito) VALUES (%s,%s,%s,%s,%s) RETURNING id, folio, estado, unidad_id",
                        folio, unidad_id, urgente, notas, self.actor.id)
        self.bd.muchos("INSERT INTO requisicion_detalle (requisicion_id, bien_id, cantidad) VALUES (%s,%s,%s)", [(q["id"], r["bien_id"], r["cantidad"]) for r in renglones])
        self.actor.auditar(self.bd, "Creó requisición", "requisicion", q["id"], folio, unidad_id, renglones=len(renglones))
        return q

    def _pedido_contrato(self, bien_id: int) -> int:
        """Piezas que ya cuentan contra el tope del contrato: requisiciones no rechazadas y entradas directas."""
        return self.bd.valor("""SELECT coalesce((SELECT sum(coalesce(d.autorizada, d.cantidad)) FROM requisicion_detalle d JOIN requisicion q ON q.id = d.requisicion_id WHERE d.bien_id = %s AND q.estado <> 'RECHAZADA'), 0)
            + coalesce((SELECT sum(l.recibida) FROM lote l JOIN compra c ON c.id = l.compra_id WHERE l.bien_id = %s AND c.requisicion_id IS NULL), 0)""", bien_id, bien_id)

    def _requisicion(self, id_: int) -> dict:
        q = self.bd.exigir("SELECT * FROM requisicion WHERE id = %s FOR UPDATE", id_, que="Requisición")
        self.actor.exigir_unidad(q["unidad_id"])
        return q

    def resolver_requisicion(self, id_: int, autorizar: bool, cantidades: dict[int, int], motivo: str | None) -> None:
        q = self._requisicion(id_)
        if q["solicito"] == self.actor.id:
            raise ErrorNegocio("Quien pide no puede autorizar su propia requisición", 403)
        if not autorizar and not motivo:
            raise ErrorNegocio("Escribe el motivo del rechazo", 422)
        self.transicion("requisicion", q, "AUTORIZADA" if autorizar else "RECHAZADA")
        self.bd.ejecutar("UPDATE requisicion SET autorizo = %s, autorizado_en = now(), motivo_rechazo = %s WHERE id = %s", self.actor.id, motivo, id_)
        if autorizar:
            for d in self.bd.todos("SELECT bien_id, cantidad FROM requisicion_detalle WHERE requisicion_id = %s", id_):
                n = cantidades.get(d["bien_id"], d["cantidad"])
                if not 0 <= n <= d["cantidad"]:
                    raise ErrorNegocio("No se puede autorizar más de lo solicitado", 422)
                self.bd.ejecutar("UPDATE requisicion_detalle SET autorizada = %s WHERE requisicion_id = %s AND bien_id = %s", n, id_, d["bien_id"])

    # ── Compra ──
    def registrar_compra(self, requisicion_id: int, proveedor: str, lotes: list[dict]) -> dict:
        q = self._requisicion(requisicion_id)
        self.transicion("requisicion", q, "COMPRADA")
        aut = {d["bien_id"]: d["autorizada"] for d in self.bd.todos("SELECT bien_id, autorizada FROM requisicion_detalle WHERE requisicion_id = %s", requisicion_id)}
        suma: dict[int, int] = {}
        for l in lotes:
            suma[l["bien_id"]] = suma.get(l["bien_id"], 0) + l["cantidad"]
        if not lotes or any(b not in aut or n > aut[b] for b, n in suma.items()):
            raise ErrorNegocio("La compra debe contener solo insumos autorizados y no rebasar la cantidad autorizada", 422)
        folio = self.bd.folio("OC")
        c = self.bd.uno("INSERT INTO compra (folio, requisicion_id, proveedor, compro) VALUES (%s,%s,%s,%s) RETURNING id, folio", folio, requisicion_id, proveedor, self.actor.id)
        self.bd.muchos("""INSERT INTO lote (compra_id, bien_id, lote, marca, modelo, registro_sanitario, caducidad, costo_unitario, cantidad)
                          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                       [(c["id"], l["bien_id"], l["lote"], l["marca"], l.get("modelo"), l["registro_sanitario"], l.get("caducidad"), l.get("costo_unitario"), l["cantidad"]) for l in lotes])
        self.actor.auditar(self.bd, "Registró compra", "compra", c["id"], folio, q["unidad_id"], requisicion=q["folio"])
        return c

    # ── Entrada: cotejo, una fila por pieza, código QR y EPC ──
    def recibir_compra(self, compra_id: int, cotejo: list[dict]) -> dict:
        self.actor.exigir("almacen.recibir")
        c = self.bd.exigir("SELECT * FROM compra WHERE id = %s FOR UPDATE", compra_id, que="Compra")
        if c["estado"] != "POR_RECIBIR":
            raise ErrorNegocio("Esta compra ya tiene entrada en almacén")
        if c["compro"] == self.actor.id:
            raise ErrorNegocio("Quien compra no puede recibir la mercancía", 403)
        q = self._requisicion(c["requisicion_id"])
        por_lote = {x["lote_id"]: x for x in cotejo}
        total = 0
        for l in self.bd.todos("SELECT l.*, b.nombre FROM lote l JOIN bien b ON b.id = l.bien_id WHERE compra_id = %s", compra_id):
            x = por_lote.get(l["id"])
            if x is None:
                raise ErrorNegocio(f"Falta contar el lote {l['lote']} de {l['nombre']}", 422)
            n = x["recibida"]
            if not 0 <= n <= l["cantidad"]:
                raise ErrorNegocio(f"Lote {l['lote']}: lo recibido no puede rebasar lo comprado ({l['cantidad']})", 422)
            if n < l["cantidad"] and not x.get("motivo"):
                raise ErrorNegocio(f"Lote {l['lote']}: explica la diferencia de {l['cantidad'] - n} piezas", 422)
            if n and l["caducidad"] and (l["caducidad"] - date.today()).days < 365 and not x.get("motivo"):
                raise ErrorNegocio(f"Lote {l['lote']}: caduca en menos de 12 meses, el mínimo del Anexo Técnico. Recíbelo solo con una justificación", 422)
            self.bd.ejecutar("UPDATE lote SET recibida = %s, diferencia_motivo = %s WHERE id = %s", n, x.get("motivo"), l["id"])
            self._crear_piezas(l["bien_id"], l["id"], q["unidad_id"], l["caducidad"], n, c["folio"])
            total += n
        self.bd.ejecutar("UPDATE compra SET estado = 'RECIBIDA', recibio = %s, recibido_en = now() WHERE id = %s", self.actor.id, compra_id)
        self.transicion("requisicion", q, "RECIBIDA")
        self.actor.auditar(self.bd, "Dio entrada a almacén", "compra", compra_id, c["folio"], q["unidad_id"], piezas=total)
        return {"piezas": total}

    def _crear_piezas(self, bien_id: int, lote_id: int, unidad_id: int, caducidad: date | None, n: int, folio: str) -> list[str]:
        """Una fila por pieza: código consecutivo del insumo (SLP-I005-000046) y EPC de 96 bits para el chip."""
        if not n:
            return []
        b = self.bd.uno("UPDATE bien SET consecutivo = consecutivo + %s WHERE id = %s RETURNING clave, consecutivo", n, bien_id)   # bloquea el renglón: no se repiten números
        codigos = [f"{b['clave']}-{i:06}" for i in range(b["consecutivo"] - n + 1, b["consecutivo"] + 1)]
        for codigo in codigos:
            p = self.bd.valor("INSERT INTO pieza (codigo, epc, bien_id, lote_id, unidad_id, caducidad) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                              codigo, secrets.token_hex(12).upper(), bien_id, lote_id, unidad_id, caducidad)
            self._mover(p, "ENTRADA", unidad_id, folio)
        return codigos

    def entrada_directa(self, unidad_id: int, bien_id: int, cantidad: int, d: dict) -> dict:
        """Mercancía que llega sin requisición o inventario inicial. El insumo ya está en el catálogo: solo se captura lo que cambia en cada entrega."""
        self.actor.exigir("almacen.recibir"); self.actor.exigir_unidad(unidad_id)
        b = self.bd.uno("""SELECT b.id, b.nombre, b.maximo_contrato FROM bien b JOIN unidad u ON u.partida_id = b.partida_id
                           WHERE b.id = %s AND u.id = %s AND b.tipo = 'INSUMO' AND b.activo FOR UPDATE OF b""", bien_id, unidad_id)
        if not b:
            raise ErrorNegocio("Elige un insumo del catálogo licitado de esta partida", 422)
        if b["maximo_contrato"] and (r := b["maximo_contrato"] - self._pedido_contrato(bien_id)) < cantidad:
            raise ErrorNegocio(f"{b['nombre']}: quedan {max(0, r)} de {b['maximo_contrato']} autorizados en el contrato")
        cad = d["caducidad"]
        if cad and cad <= date.today():
            raise ErrorNegocio("Este lote ya está caducado y no puede entrar al almacén", 422)
        if cad and (cad - date.today()).days < 365 and not d["motivo"]:
            raise ErrorNegocio("Caduca en menos de 12 meses, el mínimo del Anexo Técnico. Escribe la justificación para recibirlo", 422)
        x = self.bd.uno("SELECT caducidad FROM lote WHERE bien_id = %s AND upper(lote) = upper(%s) ORDER BY id DESC LIMIT 1", bien_id, d["lote"])
        if x and x["caducidad"] != cad:
            raise ErrorNegocio(f"El lote {d['lote']} ya está registrado con caducidad {x['caducidad']:%d/%m/%Y}. Revisa el empaque" if x["caducidad"] else f"El lote {d['lote']} ya está registrado sin caducidad. Revisa el empaque", 422)
        folio = self.bd.folio("ENT")
        c = self.bd.valor("""INSERT INTO compra (folio, proveedor, estado, recibio, recibido_en, unidad_id, documento) VALUES (%s,%s,'RECIBIDA',%s,now(),%s,%s) RETURNING id""",
                          folio, d["proveedor"], self.actor.id, unidad_id, d["documento"])
        l = self.bd.valor("""INSERT INTO lote (compra_id, bien_id, lote, marca, modelo, registro_sanitario, caducidad, cantidad, recibida, diferencia_motivo)
                             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""", c, bien_id, d["lote"], d["marca"], d["modelo"], d["registro_sanitario"], cad, cantidad, cantidad, d["motivo"])
        cod = self._crear_piezas(bien_id, l, unidad_id, cad, cantidad, folio)
        self.actor.auditar(self.bd, "Registró entrada directa", "compra", c, folio, unidad_id, insumo=b["nombre"], piezas=cantidad, lote=d["lote"], documento=d["documento"])
        return {"id": c, "folio": folio, "piezas": cantidad, "primero": cod[0], "ultimo": cod[-1]}

    def _mover(self, pieza_id: int, tipo: str, unidad_id: int, referencia: str | None = None, nota: str | None = None) -> None:
        self.bd.ejecutar("INSERT INTO movimiento (pieza_id, tipo, unidad_id, referencia, nota, usuario_id) VALUES (%s,%s,%s,%s,%s,%s)",
                         pieza_id, tipo, unidad_id, referencia, nota, self.actor.id)

    def cambiar_piezas(self, ids: list[int], estado: str, tipo: str, referencia: str | None, solicitud_id: int | None, nota: str | None = None) -> None:
        for i in ids:
            u = self.bd.valor("UPDATE pieza SET estado = %s, solicitud_id = %s WHERE id = %s RETURNING unidad_id", estado, solicitud_id, i)
            self._mover(i, tipo, u, referencia, nota)

    def buscar_codigo(self, codigo: str, unidad_id: int) -> dict:
        """Acepta el código del QR o el EPC de la etiqueta RFID."""
        p = self.bd.uno("""SELECT p.*, b.nombre, b.clave FROM pieza p JOIN bien b ON b.id = p.bien_id
                           WHERE (p.codigo = %s OR p.epc = %s) FOR UPDATE OF p""", codigo.strip().upper(), codigo.strip().upper())
        if not p:
            raise ErrorNegocio(f"El código {codigo} no existe en el inventario", 404)
        if p["unidad_id"] != unidad_id:
            raise ErrorNegocio(f"La pieza {p['codigo']} pertenece a otra unidad médica")
        return p

    # ── Reserva PEPS / PCPS ──
    def reservar(self, unidad_id: int, bien_id: int, cantidad: int, solicitud_id: int, folio: str, para: date, urgencia: bool) -> int:
        """Aparta hasta `cantidad` piezas y devuelve cuántas consiguió. Lo programado no toca la reserva de urgencia."""
        libres = self.bd.todos(f"""SELECT p.id FROM pieza p WHERE p.unidad_id = %s AND p.bien_id = %s AND p.estado = 'DISPONIBLE'
                                   AND (p.caducidad IS NULL OR p.caducidad > %s) ORDER BY {ORDEN_PEPS} FOR UPDATE""", unidad_id, bien_id, para)
        tope = len(libres)
        if not urgencia:
            tope -= self.bd.valor("SELECT reserva_urgencia FROM stock_parametro WHERE unidad_id = %s AND bien_id = %s", unidad_id, bien_id) or 0
        ids = [f["id"] for f in libres[:max(0, min(cantidad, tope))]]
        self.cambiar_piezas(ids, "RESERVADA", "RESERVA", folio, solicitud_id)
        return len(ids)

    # ── Devoluciones de sala ──
    def confirmar_devolucion(self, codigos: list[str], unidad_id: int) -> dict:
        self.actor.exigir("almacen.devolucion"); self.actor.exigir_unidad(unidad_id)
        ok, solicitudes = [], set()
        for c in codigos:
            p = self.buscar_codigo(c, unidad_id)
            if p["estado"] != "EN_DEVOLUCION":
                raise ErrorNegocio(f"La pieza {p['codigo']} no está pendiente de devolución")
            declaro = self.bd.valor("SELECT usuario_id FROM movimiento WHERE pieza_id = %s AND tipo = 'DEVOLUCION_DECLARADA' ORDER BY id DESC LIMIT 1", p["id"])
            if declaro == self.actor.id:
                raise ErrorNegocio("Quien declara la devolución no puede confirmarla", 403)
            s = self.bd.uno("SELECT * FROM solicitud WHERE id = %s FOR UPDATE", p["solicitud_id"])
            self.cambiar_piezas([p["id"]], "DISPONIBLE", "DEVOLUCION_CONFIRMADA", s["folio"], None)
            solicitudes.add(s["id"]); ok.append(p["codigo"])
        cerradas = []
        for sid in solicitudes:
            if not self.bd.valor("SELECT count(*) FROM pieza WHERE solicitud_id = %s AND estado = 'EN_DEVOLUCION'", sid):
                s = self.bd.uno("SELECT * FROM solicitud WHERE id = %s FOR UPDATE", sid)
                self.transicion("solicitud", s, "CONCILIADA"); cerradas.append(s["folio"])
        return {"confirmadas": ok, "conciliadas": cerradas}

    # ── Traslados y bajas ──
    def trasladar(self, origen: int, destino: int, codigos: list[str]) -> dict:
        self.actor.exigir("almacen.trasladar"); self.actor.exigir_unidad(origen); self.actor.exigir_unidad(destino)
        part = self.bd.todos("SELECT DISTINCT partida_id FROM unidad WHERE id = ANY(%s)", [origen, destino])
        if len(part) != 1 or origen == destino:
            raise ErrorNegocio("El traslado debe ser entre dos unidades distintas de la misma partida", 422)
        if not codigos:
            raise ErrorNegocio("Escanea al menos una pieza", 422)
        folio = self.bd.folio("TRA")
        t = self.bd.uno("INSERT INTO traslado (folio, origen_id, destino_id, envio) VALUES (%s,%s,%s,%s) RETURNING id, folio", folio, origen, destino, self.actor.id)
        for c in codigos:
            p = self.buscar_codigo(c, origen)
            if p["estado"] != "DISPONIBLE":
                raise ErrorNegocio(f"La pieza {p['codigo']} no está disponible")
            self.cambiar_piezas([p["id"]], "EN_TRASLADO", "SALIDA_TRASLADO", folio, None)
            self.bd.ejecutar("INSERT INTO traslado_pieza VALUES (%s,%s)", t["id"], p["id"])
        self.actor.auditar(self.bd, "Envió traslado", "traslado", t["id"], folio, origen, piezas=len(codigos))
        return t

    def recibir_traslado(self, id_: int) -> None:
        t = self.bd.exigir("SELECT * FROM traslado WHERE id = %s FOR UPDATE", id_, que="Traslado")
        self.actor.exigir("almacen.recibir", "cirugia.surtir"); self.actor.exigir_unidad(t["destino_id"])
        if t["estado"] != "EN_TRASLADO":
            raise ErrorNegocio("Este traslado ya se recibió")
        if t["envio"] == self.actor.id:
            raise ErrorNegocio("Quien envía el traslado no puede recibirlo", 403)
        for p in self.bd.todos("SELECT pieza_id FROM traslado_pieza WHERE traslado_id = %s", id_):
            self.bd.ejecutar("UPDATE pieza SET unidad_id = %s, estado = 'DISPONIBLE' WHERE id = %s", t["destino_id"], p["pieza_id"])
            self._mover(p["pieza_id"], "ENTRADA_TRASLADO", t["destino_id"], t["folio"])
        self.bd.ejecutar("UPDATE traslado SET estado = 'RECIBIDO', recibio = %s, recibido_en = now() WHERE id = %s", self.actor.id, id_)
        self.actor.auditar(self.bd, "Recibió traslado", "traslado", id_, t["folio"], t["destino_id"])

    def dar_baja(self, codigo: str, unidad_id: int, motivo: str) -> None:
        self.actor.exigir("almacen.trasladar"); self.actor.exigir_unidad(unidad_id)
        p = self.buscar_codigo(codigo, unidad_id)
        if p["estado"] != "DISPONIBLE":
            raise ErrorNegocio("Solo se pueden dar de baja piezas disponibles")
        self.cambiar_piezas([p["id"]], "BAJA", "BAJA", None, None, motivo)
        self.actor.auditar(self.bd, "Dio de baja una pieza", "pieza", p["id"], p["codigo"], unidad_id, motivo=motivo)
