"""Configuración por variables de entorno."""
import os
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("America/Mexico_City")


@dataclass(frozen=True)
class Config:
    bd: str = os.getenv("SGA_BD", "postgresql://sga@localhost:5432/sga")
    archivos: Path = field(default_factory=lambda: Path(os.getenv("SGA_ARCHIVOS", "./archivos")))
    cookie_segura: bool = os.getenv("SGA_COOKIE_SEGURA", "1") == "1"
    horas_sesion: int = int(os.getenv("SGA_HORAS_SESION", "10"))
    minutos_inactividad: int = int(os.getenv("SGA_MINUTOS_INACTIVIDAD", "15"))
    secreto: str = os.getenv("SGA_SECRETO", "")            # cifra los secretos del código de verificación
    max_archivo: int = 20 * 1024 * 1024
    licitacion: str = os.getenv("SGA_LICITACION", "LA-56-AYO-056AYO954-N-258-2026")
    proveedor: str = os.getenv("SGA_PROVEEDOR", "Zagapharm")
    telefono_cat: str = os.getenv("SGA_TELEFONO_CAT", "Por definir")


config = Config()
