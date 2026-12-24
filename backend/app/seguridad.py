"""Contraseñas, sesiones, permisos por perfil y alcance por unidad."""
import base64, hashlib, hmac, os, secrets, time
from dataclasses import dataclass, field
from typing import Iterator
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, Request
from psycopg.types.json import Jsonb
from .bd import BD, ErrorNegocio, pool
from .config import config

COOKIE = "sga_sesion"
MAX_INTENTOS = 5                # por cuenta
MAX_POR_IP = 30                 # contraseñas o códigos fallidos por dirección cada 15 minutos; un hospital comparte dirección


def cifrar_clave(clave: str) -> str:
    sal = os.urandom(16)
    h = hashlib.scrypt(clave.encode(), salt=sal, n=2**14, r=8, p=1)
    return f"scrypt${base64.b64encode(sal).decode()}${base64.b64encode(h).decode()}"


def verificar_clave(clave: str, guardada: str) -> bool:
    _, sal, h = guardada.split("$")
    calc = hashlib.scrypt(clave.encode(), salt=base64.b64decode(sal), n=2**14, r=8, p=1)
    return hmac.compare_digest(calc, base64.b64decode(h))


CLAVE_SENUELO = cifrar_clave(secrets.token_hex(8))   # iguala el tiempo de respuesta cuando el usuario no existe
resumen = lambda t: hashlib.sha256(t.encode()).hexdigest()


def validar_clave_nueva(clave: str) -> None:
    if len(clave) < 10 or clave.isalpha() or clave.isdigit():
        raise ErrorNegocio("La contraseña necesita al menos 10 caracteres, con letras y números", 422)


# ── Código de verificación (TOTP, RFC 6238): el de Google Authenticator, Microsoft Authenticator y similares ──
def _cifrador() -> Fernet:
    if len(config.secreto) < 24:
        raise ErrorNegocio("Falta configurar SGA_SECRETO en el servidor. Avisa a la persona de sistemas", 503)
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(config.secreto.encode()).digest()))


def cifrar_secreto(t: str) -> str: return _cifrador().encrypt(t.encode()).decode()


def codigo_totp(secreto: str, paso: int) -> str:
    h = hmac.new(base64.b32decode(secreto), paso.to_bytes(8, "big"), hashlib.sha1).digest(); i = h[-1] & 15
    return f"{(int.from_bytes(h[i:i + 4], 'big') & 0x7FFFFFFF) % 10 ** 6:06}"


def verificar_totp(cifrado: str, codigo: str, ultimo: int) -> int | None:
    """Devuelve el paso de 30 segundos que coincide. Tolera un paso de desfase y no acepta dos veces el mismo código."""
    try:
        sec = _cifrador().decrypt(cifrado.encode()).decode()
    except InvalidToken:
        raise ErrorNegocio("SGA_SECRETO cambió en el servidor. El administrador debe restablecer el código de verificación", 503)
    ya = int(time.time()) // 30; bien = [p for p in (ya - 1, ya, ya + 1) if hmac.compare_digest(codigo_totp(sec, p), codigo)]
    return next((p for p in bien if p > ultimo), None)


def nuevos_respaldos() -> list[str]:
    return ["".join(secrets.choice("23456789abcdefghjkmnpqrstuvwxyz") for _ in range(10)) for _ in range(8)]


def comprobar_codigo(bd: BD, u: dict, codigo: str) -> bool:
    """Acepta el código del teléfono o uno de respaldo, que se gasta al usarlo. `u` debe venir bloqueado con FOR UPDATE."""
    c = codigo.replace(" ", "").replace("-", "").lower()
    if c.isascii() and c.isdigit() and len(c) == 6:
        paso = verificar_totp(u["totp_secreto"], c, u["totp_paso"])
        if paso: bd.ejecutar("UPDATE usuario SET totp_paso = %s WHERE id = %s", paso, u["id"])
        return paso is not None
    if resumen(c) in u["totp_respaldo"]:
        bd.ejecutar("UPDATE usuario SET totp_respaldo = array_remove(totp_respaldo, %s) WHERE id = %s", resumen(c), u["id"])
        return True
    return False


@dataclass
class Actor:
    """Persona en sesión: quién es, qué puede hacer y sobre qué unidades."""
    id: int
    usuario: str
    nombre: str
    perfil: str
    perfil_nombre: str
    organizacion: str
    alcance: str
    debe_cambiar_clave: bool
    totp_activo: bool
    exige_2fa: bool
    ip: str
    permisos: set[str] = field(default_factory=set)
    unidades: list[int] = field(default_factory=list)

    def puede(self, permiso: str) -> bool:
        return permiso in self.permisos

    def exigir(self, *permisos: str) -> None:
        if not any(p in self.permisos for p in permisos):
            raise ErrorNegocio("Tu perfil no permite esta acción", 403)

    def exigir_unidad(self, unidad_id: int) -> None:
        if unidad_id not in self.unidades:
            raise ErrorNegocio("Esta unidad médica está fuera de tu alcance", 403)

    def auditar(self, bd: BD, accion: str, entidad: str | None = None, entidad_id: int | None = None,
                folio: str | None = None, unidad_id: int | None = None, **detalle) -> None:
        bd.ejecutar("INSERT INTO bitacora (usuario_id, accion, entidad, entidad_id, folio, unidad_id, detalle, ip) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    self.id, accion, entidad, entidad_id, folio, unidad_id, Jsonb(detalle) if detalle else None, self.ip)


def cargar_actor(bd: BD, usuario_id: int, ip: str = "") -> Actor:
    u = bd.exigir("""SELECT u.id, u.usuario, u.nombre, u.perfil, p.nombre perfil_nombre, p.organizacion, p.alcance, u.debe_cambiar_clave, u.totp_activo, p.exige_2fa
                     FROM usuario u JOIN perfil p ON p.clave = u.perfil WHERE u.id = %s AND u.activo AND NOT u.bloqueado""", usuario_id, que="Usuario")
    a = Actor(**u, ip=ip)
    a.permisos = {f["permiso"] for f in bd.todos("SELECT permiso FROM perfil_permiso WHERE perfil = %s", a.perfil)}
    if a.alcance == "GLOBAL":
        filas = bd.todos("SELECT id FROM unidad WHERE activo ORDER BY id")
    else:
        filas = bd.todos("""SELECT DISTINCT u.id FROM unidad u JOIN usuario_alcance a ON a.unidad_id = u.id OR a.partida_id = u.partida_id
                            WHERE a.usuario_id = %s AND u.activo ORDER BY u.id""", a.id)
    a.unidades = [f["id"] for f in filas]
    return a


def obtener_bd() -> Iterator[BD]:
    with pool.connection() as con:
        yield BD(con)


def ip_de(req: Request) -> str:
    return req.headers.get("x-real-ip") or (req.client.host if req.client else "")


def actor_sesion(req: Request, bd: BD = Depends(obtener_bd, scope="function")) -> Actor:
    """La sesión vence por horas o por inactividad. Solo cuenta como actividad lo que hace la persona (x-activa), no las consultas automáticas."""
    token = req.cookies.get(COOKIE)
    fila = token and bd.uno("SELECT usuario_id, ultima_actividad < now() - interval '30 seconds' vieja FROM sesion WHERE token_hash = %s AND expira_en > now() AND ultima_actividad > now() - make_interval(mins => %s)", resumen(token), config.minutos_inactividad)
    if not fila:
        raise ErrorNegocio("Tu sesión terminó. Vuelve a entrar", 401)
    if fila["vieja"] and req.headers.get("x-activa") == "1":
        bd.ejecutar("UPDATE sesion SET ultima_actividad = now() WHERE token_hash = %s", resumen(token))
    return cargar_actor(bd, fila["usuario_id"], ip_de(req))


def actor_actual(a: Actor = Depends(actor_sesion)) -> Actor:
    if a.debe_cambiar_clave:
        raise ErrorNegocio("Cambia tu contraseña temporal para continuar", 403, {"cambiar_clave": True})
    if a.exige_2fa and not a.totp_activo:
        raise ErrorNegocio("Activa tu código de verificación para continuar", 403, {"activar_2fa": True})
    return a


def iniciar_sesion(bd: BD, usuario: str, clave: str, ip: str, codigo: str | None = None) -> str | None:
    """Devuelve el token, o None si la contraseña es correcta y falta el código. Los fallos se guardan aunque la petición termine en error."""
    if bd.valor("SELECT count(*) FROM acceso_fallido WHERE ip = %s AND creado_en > now() - interval '15 minutes'", ip) >= MAX_POR_IP:
        raise ErrorNegocio("Demasiados intentos desde esta red. Espera 15 minutos", 429)
    u = bd.uno("SELECT id, clave_hash, intentos, bloqueado, activo, totp_activo, totp_secreto, totp_paso, totp_respaldo FROM usuario WHERE usuario = %s FOR UPDATE", usuario.strip().lower())
    correcta = verificar_clave(clave, u["clave_hash"] if u else CLAVE_SENUELO)

    def falla(mensaje: str, accion: str):
        bd.ejecutar("INSERT INTO acceso_fallido (ip) VALUES (%s)", ip); bd.ejecutar("DELETE FROM acceso_fallido WHERE creado_en < now() - interval '1 day'")
        if u and u["activo"] and not u["bloqueado"]:
            n = u["intentos"] + 1
            bd.ejecutar("UPDATE usuario SET intentos = %s, bloqueado = %s WHERE id = %s", n, n >= MAX_INTENTOS, u["id"])
            bd.ejecutar("INSERT INTO bitacora (usuario_id, accion, ip) VALUES (%s, %s, %s)", u["id"], accion, ip)
        bd.con.commit()
        raise ErrorNegocio(mensaje, 401)

    if not u or not u["activo"]:
        falla("Usuario o contraseña incorrectos", "")
    if u["bloqueado"]:
        raise ErrorNegocio("Cuenta bloqueada. Pide al administrador del sistema que la desbloquee", 423)
    if not correcta:
        falla("Usuario o contraseña incorrectos", "Intento de acceso fallido")
    if u["totp_activo"]:
        if not codigo:
            return None
        if not comprobar_codigo(bd, u, codigo):
            falla("El código no es correcto o ya se usó. Escribe el que aparece ahora en tu teléfono", "Código de verificación incorrecto")
    token = secrets.token_urlsafe(32)
    bd.ejecutar("UPDATE usuario SET intentos = 0 WHERE id = %s", u["id"])
    bd.ejecutar("DELETE FROM sesion WHERE expira_en < now() OR ultima_actividad < now() - make_interval(mins => %s)", config.minutos_inactividad)
    bd.ejecutar("INSERT INTO sesion (token_hash, usuario_id, expira_en, ip) VALUES (%s, %s, now() + make_interval(hours => %s), %s)",
                resumen(token), u["id"], config.horas_sesion, ip)
    bd.ejecutar("INSERT INTO bitacora (usuario_id, accion, ip) VALUES (%s, 'Inició sesión', %s)", u["id"], ip)
    return token
