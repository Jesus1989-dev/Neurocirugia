"""Clase base de los servicios: transacción, actor y flujo de estados configurable."""
from ..bd import BD, ErrorNegocio
from ..seguridad import Actor

NOMBRES = {"solicitud": "La solicitud", "requisicion": "La requisición", "cedula": "La cédula", "ticket": "El reporte"}


class Servicio:
    def __init__(self, bd: BD, actor: Actor):
        self.bd, self.actor = bd, actor

    def transicion(self, entidad: str, fila: dict, hasta: str) -> None:
        """Valida contra la tabla flujo y cambia el estado. `fila` debe venir bloqueada con FOR UPDATE."""
        f = self.bd.uno("SELECT accion, permiso FROM flujo WHERE entidad = %s AND desde = %s AND hasta = %s", entidad, fila["estado"], hasta)
        if not f:
            raise ErrorNegocio(f"{NOMBRES[entidad]} está en «{fila['estado'].replace('_', ' ').lower()}» y no admite este paso")
        self.actor.exigir(f["permiso"])
        self.bd.ejecutar(f"UPDATE {entidad} SET estado = %s WHERE id = %s", hasta, fila["id"])
        self.actor.auditar(self.bd, f["accion"], entidad, fila["id"], fila["folio"], fila.get("unidad_id"), desde=fila["estado"], hasta=hasta)
        fila["estado"] = hasta
