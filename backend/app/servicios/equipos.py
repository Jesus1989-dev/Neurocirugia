"""Equipo médico en comodato, mantenimientos, mesa de ayuda 24/7 y supervisión semanal."""
from datetime import date, datetime
from ..bd import ErrorNegocio
from ..config import ZONA
from .cirugia import ServicioCirugia

HORAS_CORRECTIVO = 12      # Anexo Técnico, numeral 5
FALLAS_PARA_SUSTITUIR, VENTANA_DIAS = 3, 30


class ServicioEquipos(ServicioCirugia):
    def _equipo(self, id_: int) -> dict:
        e = self.bd.exigir("SELECT * FROM equipo WHERE id = %s FOR UPDATE", id_, que="Equipo")
        self.actor.exigir_unidad(e["unidad_id"])
        return e

    def actualizar(self, id_: int, d: dict) -> None:
        self.actor.exigir("equipo.gestionar")
        e = self._equipo(id_)
        nuevo = {**e, **d}
        if nuevo["estado"] == "OPERATIVO":
            falta = [n for k, n in (("marca", "marca"), ("modelo", "modelo"), ("serie", "número de serie"), ("anio_fabricacion", "año de fabricación"), ("fecha_instalacion", "fecha de instalación")) if not nuevo[k]]
            if falta:
                raise ErrorNegocio("Para dejarlo operativo falta: " + ", ".join(falta), 422)
            if nuevo["anio_fabricacion"] < date.today().year - 5:
                raise ErrorNegocio("El Anexo Técnico no admite equipos con más de 5 años de antigüedad", 422)
        campos = [k for k in d if d[k] != e[k]]
        if not campos:
            return
        self.bd.ejecutar(f"UPDATE equipo SET {', '.join(k + ' = %s' for k in campos)} WHERE id = %s", *(d[k] for k in campos), id_)
        self.actor.auditar(self.bd, "Actualizó equipo", "equipo", id_, e["codigo"], e["unidad_id"], campos=campos)

    def programar(self, id_: int, fechas: list[date], notas: str | None) -> None:
        self.actor.exigir("equipo.gestionar")
        e = self._equipo(id_)
        self.bd.muchos("INSERT INTO mantenimiento (equipo_id, tipo, programado, notas) VALUES (%s,'PREVENTIVO',%s,%s)", [(id_, f, notas) for f in fechas])
        self.actor.auditar(self.bd, "Programó mantenimiento", "equipo", id_, e["codigo"], e["unidad_id"], fechas=[str(f) for f in fechas])

    def cerrar_mantenimiento(self, id_: int, realizado: date, notas: str | None) -> None:
        self.actor.exigir("equipo.gestionar")
        m = self.bd.exigir("SELECT * FROM mantenimiento WHERE id = %s FOR UPDATE", id_, que="Mantenimiento")
        e = self._equipo(m["equipo_id"])
        if m["estado"] == "REALIZADO":
            raise ErrorNegocio("Este mantenimiento ya está cerrado")
        if not self.bd.uno("SELECT 1 FROM documento WHERE entidad = 'mantenimiento' AND entidad_id = %s AND tipo = 'ORDEN_SERVICIO'", id_):
            raise ErrorNegocio("Sube la orden de servicio firmada antes de cerrarlo")
        self.bd.ejecutar("UPDATE mantenimiento SET estado = 'REALIZADO', realizado = %s, notas = coalesce(%s, notas), realizo = %s WHERE id = %s", realizado, notas, self.actor.id, id_)
        self.actor.auditar(self.bd, "Cerró mantenimiento", "equipo", e["id"], e["codigo"], e["unidad_id"])

    # ── Mesa de ayuda ──
    def abrir_ticket(self, unidad_id: int, tipo: str, equipo_id: int | None, descripcion: str, bien_id: int | None = None) -> dict:
        self.actor.exigir("ticket.crear"); self.actor.exigir_unidad(unidad_id)
        fallas = 0
        if tipo != "EQUIPO": equipo_id = None
        if tipo != "INSUMO": bien_id = None
        elif not bien_id or not self.bd.uno("SELECT 1 FROM bien b JOIN unidad u ON u.partida_id = b.partida_id WHERE b.id = %s AND u.id = %s AND b.tipo = 'INSUMO' AND b.activo", bien_id, unidad_id):
            raise ErrorNegocio("Elige del catálogo el insumo que falta o falló", 422)
        if tipo == "EQUIPO":
            if not equipo_id:
                raise ErrorNegocio("Elige el equipo que falló", 422)
            e = self._equipo(equipo_id)
            if e["unidad_id"] != unidad_id:
                raise ErrorNegocio("El equipo está en otra unidad", 422)
            self.bd.ejecutar("UPDATE equipo SET estado = 'FUERA_DE_SERVICIO' WHERE id = %s", equipo_id)
            fallas = 1 + self.bd.valor("SELECT count(*) FROM ticket WHERE equipo_id = %s AND creado_en > now() - make_interval(days => %s)", equipo_id, VENTANA_DIAS)
        folio = self.bd.folio("CAT")
        t = self.bd.uno("""INSERT INTO ticket (folio, unidad_id, equipo_id, tipo, descripcion, reporto, bien_id, limite_en) VALUES (%s,%s,%s,%s,%s,%s,%s, now() + make_interval(hours => %s))
                           RETURNING id, folio, limite_en""", folio, unidad_id, equipo_id, tipo, descripcion, self.actor.id, bien_id, HORAS_CORRECTIVO)
        self.actor.auditar(self.bd, "Levantó reporte de falla", "ticket", t["id"], folio, unidad_id)
        return {**t, "fallas_30_dias": fallas, "debe_sustituirse": fallas >= FALLAS_PARA_SUSTITUIR}

    def mover_ticket(self, id_: int, solucion: str | None) -> None:
        t = self.bd.exigir("SELECT * FROM ticket WHERE id = %s FOR UPDATE", id_, que="Reporte")
        self.actor.exigir_unidad(t["unidad_id"])
        if t["estado"] == "ABIERTO":
            self.transicion("ticket", t, "EN_ATENCION")
            self.bd.ejecutar("UPDATE ticket SET atiende = %s WHERE id = %s", self.actor.id, id_)
            if t["equipo_id"]:
                self.bd.ejecutar("UPDATE equipo SET estado = 'EN_MANTENIMIENTO' WHERE id = %s", t["equipo_id"])
            return
        if not solucion:
            raise ErrorNegocio("Describe la solución para cerrar el reporte", 422)
        self.transicion("ticket", t, "CERRADO")
        self.bd.ejecutar("UPDATE ticket SET cerrado_en = now(), solucion = %s WHERE id = %s", solucion, id_)
        if t["equipo_id"]:
            self.bd.ejecutar("UPDATE equipo SET estado = 'OPERATIVO' WHERE id = %s", t["equipo_id"])
            self.bd.ejecutar("""INSERT INTO mantenimiento (equipo_id, tipo, programado, realizado, estado, ticket_id, notas, realizo)
                                VALUES (%s,'CORRECTIVO',%s,current_date,'REALIZADO',%s,%s,%s)""", t["equipo_id"], t["creado_en"].astimezone(ZONA).date(), id_, solucion, self.actor.id)

    # ── Personal técnico fuera de horario ──
    def pedir_tecnico(self, unidad_id: int, cuando: datetime, motivo: str) -> dict:
        self.actor.exigir("tecnico.solicitar"); self.actor.exigir_unidad(unidad_id)
        folio = self.bd.folio("TEC")
        t = self.bd.uno("INSERT INTO solicitud_tecnico (folio, unidad_id, requerido_en, motivo, solicito) VALUES (%s,%s,%s,%s,%s) RETURNING id, folio", folio, unidad_id, cuando, motivo, self.actor.id)
        self.actor.auditar(self.bd, "Solicitó personal técnico", "solicitud_tecnico", t["id"], folio, unidad_id)
        return t

    def asignar_tecnico(self, id_: int, tecnico_id: int) -> None:
        self.actor.exigir("tecnico.asignar")
        t = self.bd.exigir("SELECT * FROM solicitud_tecnico WHERE id = %s FOR UPDATE", id_, que="Solicitud")
        self.actor.exigir_unidad(t["unidad_id"])
        if not self.bd.uno("SELECT 1 FROM usuario WHERE id = %s AND perfil = 'TECNICO' AND activo", tecnico_id):
            raise ErrorNegocio("Elige un técnico activo", 422)
        self.bd.ejecutar("UPDATE solicitud_tecnico SET tecnico_id = %s, estado = 'ASIGNADA' WHERE id = %s", tecnico_id, id_)
        self.actor.auditar(self.bd, "Asignó técnico", "solicitud_tecnico", id_, t["folio"], t["unidad_id"], tecnico_id=tecnico_id)

    # ── Revisión semanal (jueves o viernes) ──
    def revisar_inventario(self, unidad_id: int, conteo: list[dict], observaciones: str | None) -> dict:
        self.actor.exigir("inventario.revisar"); self.actor.exigir_unidad(unidad_id)
        ex = {e["bien_id"]: e for e in self.bd.todos("SELECT bien_id, disponible + reservada sistema, minimo FROM v_existencia WHERE unidad_id = %s", unidad_id)}
        cont = {c["bien_id"]: c["contado"] for c in conteo}
        if set(cont) != set(ex):
            raise ErrorNegocio("Cuenta todos los insumos del catálogo de la unidad", 422)
        suf = all(cont[b] >= ex[b]["minimo"] for b in ex)
        folio = self.bd.folio("INV")
        r = self.bd.uno("""INSERT INTO revision_inventario (folio, unidad_id, semana, suficiente, observaciones, reviso)
                           VALUES (%s,%s,date_trunc('week', now())::date,%s,%s,%s) RETURNING id, folio, suficiente""", folio, unidad_id, suf, observaciones, self.actor.id)
        self.bd.muchos("INSERT INTO revision_detalle VALUES (%s,%s,%s,%s,%s)", [(r["id"], b, ex[b]["sistema"], cont[b], ex[b]["minimo"]) for b in ex])
        self.actor.auditar(self.bd, "Capturó revisión semanal", "revision_inventario", r["id"], folio, unidad_id, suficiente=suf)
        return r

    def validar_revision(self, id_: int) -> None:
        self.actor.exigir("inventario.validar")
        r = self.bd.exigir("SELECT * FROM revision_inventario WHERE id = %s FOR UPDATE", id_, que="Revisión")
        self.actor.exigir_unidad(r["unidad_id"])
        if r["estado"] != "POR_VALIDAR":
            raise ErrorNegocio("Esta revisión ya está validada")
        self.bd.ejecutar("UPDATE revision_inventario SET estado = 'VALIDADA', valido = %s, validado_en = now() WHERE id = %s", self.actor.id, id_)
        self.actor.auditar(self.bd, "Validó revisión semanal", "revision_inventario", id_, r["folio"], r["unidad_id"])
