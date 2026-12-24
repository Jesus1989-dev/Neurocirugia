"""Acceso a PostgreSQL. Cada petición trabaja en una sola transacción."""
from typing import Any
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from .config import config

pool = ConnectionPool(config.bd, min_size=1, max_size=12, open=False,
                      kwargs={"row_factory": dict_row, "options": "-c search_path=sga -c timezone=America/Mexico_City"})


class ErrorNegocio(Exception):
    """Regla de negocio incumplida; se muestra tal cual a la persona usuaria."""
    def __init__(self, mensaje: str, codigo: int = 409, extra: Any = None):
        super().__init__(mensaje)
        self.mensaje, self.codigo, self.extra = mensaje, codigo, extra


class BD:
    def __init__(self, con: Connection):
        self.con = con

    def todos(self, sql: str, *p) -> list[dict]:
        return self.con.execute(sql, p).fetchall()

    def uno(self, sql: str, *p) -> dict | None:
        return self.con.execute(sql, p).fetchone()

    def valor(self, sql: str, *p):
        f = self.con.execute(sql, p).fetchone()
        return next(iter(f.values())) if f else None

    def ejecutar(self, sql: str, *p) -> int:
        return self.con.execute(sql, p).rowcount

    def muchos(self, sql: str, filas: list[tuple]) -> None:
        with self.con.cursor() as c:
            c.executemany(sql, filas)

    def exigir(self, sql: str, *p, que: str = "Registro") -> dict:
        f = self.uno(sql, *p)
        if not f:
            raise ErrorNegocio(f"{que} no encontrado", 404)
        return f

    def folio(self, serie: str) -> str:
        return self.valor("SELECT nuevo_folio(%s)", serie)
