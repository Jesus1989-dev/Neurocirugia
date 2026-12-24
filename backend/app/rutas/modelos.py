"""Datos de entrada de la API. Cualquier campo desconocido se rechaza."""
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Largo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Codigo = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=4, max_length=40)]
Curp = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Z]{4}\d{6}[A-Z0-9]{8}$")]
Cant = Annotated[int, Field(gt=0, le=100000)]
Cero = Annotated[int, Field(ge=0, le=100000)]


class M(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Acceso(M): usuario: Texto; clave: Annotated[str, Field(max_length=200)]; codigo: Annotated[str, Field(max_length=20)] | None = None
class Codigo2fa(M): codigo: Annotated[str, Field(min_length=6, max_length=20)]
class Quitar2fa(Codigo2fa): clave: Annotated[str, Field(max_length=200)]
class CambioClave(M): actual: Annotated[str, Field(max_length=200)]; nueva: Annotated[str, Field(max_length=200)]
class Renglon(M): bien_id: int; cantidad: Cant
class Requisicion(M): unidad_id: int; renglones: list[Renglon]; urgente: bool = False; notas: Largo | None = None
class Resolucion(M): autorizar: bool; cantidades: dict[int, Cero] = {}; motivo: Largo | None = None
class Lote(M):
    bien_id: int; cantidad: Cant; lote: Texto; marca: Texto; modelo: Texto | None = None; registro_sanitario: Texto
    caducidad: date | None = None; costo_unitario: Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)] | None = None
class Compra(M): requisicion_id: int; proveedor: Texto; lotes: list[Lote]
class Cotejo(M): lote_id: int; recibida: Cero; motivo: Texto | None = None
class Recepcion(M): cotejo: list[Cotejo]
class Entrada(M):
    unidad_id: int; bien_id: int; cantidad: Annotated[int, Field(gt=0, le=1000)]; lote: Texto; caducidad: date | None = None; marca: Texto; modelo: Texto | None = None
    registro_sanitario: Texto; proveedor: Texto; documento: Texto; motivo: Texto | None = None
class Codigos(M): codigos: Annotated[list[Codigo], Field(min_length=1, max_length=500)]
class CodigosUnidad(Codigos): unidad_id: int
class Traslado(Codigos): origen_id: int; destino_id: int
class Baja(M): unidad_id: int; codigo: Codigo; motivo: Texto
class Parametro(M): unidad_id: int; bien_id: int; minimo: Cero; maximo: Cero | None = None; reserva_urgencia: Cero = 0
class Paciente(M):
    unidad_id: int; expediente: Texto; curp: Curp | None = None; nombre: Texto; apellido_paterno: Texto; apellido_materno: Texto | None = None
    fecha_nacimiento: date; sexo: Literal["F", "M", "X"]
class Solicitud(M):
    tipo: Literal["PROGRAMADA", "URGENCIA"]; unidad_id: int; paciente_id: int; procedimiento_id: int; diagnostico_clave: Texto | None = None; diagnostico: Texto
    primera_vez: bool; fecha_cirugia: AwareDatetime; sala: Texto | None = None; notas: Largo | None = None; bienes: list[Renglon]
class Motivo(M): motivo: Largo
class Destino(M): codigo: Codigo; destino: Literal["USADA", "DEVUELTA", "CONTAMINADA"]; nota: Texto | None = None
class Usado(M): bien_id: int; usado: bool
class Conciliacion(M): piezas: list[Destino]; equipos: list[Usado] = []; series: list[int] = []
class Validacion(M): aprobar: bool; motivo: Largo | None = None
class Corte(M): unidad_id: int; anio: Annotated[int, Field(ge=2026, le=2100)]; mes: Annotated[int, Field(ge=1, le=12)]; cfdi_uuid: Texto | None = None
class Equipo(M):
    marca: Texto | None = None; modelo: Texto | None = None; serie: Texto | None = None; anio_fabricacion: Annotated[int, Field(ge=2000, le=2100)] | None = None
    registro_sanitario: Texto | None = None; accesorios: Largo | None = None; ubicacion: Texto | None = None; fecha_instalacion: date | None = None
    estado: Literal["POR_INSTALAR", "OPERATIVO", "EN_MANTENIMIENTO", "FUERA_DE_SERVICIO", "RETIRADO"]
class Programa(M): fechas: Annotated[list[date], Field(min_length=1, max_length=24)]; notas: Largo | None = None
class CierreMto(M): realizado: date; notas: Largo | None = None
class Ticket(M): unidad_id: int; tipo: Literal["EQUIPO", "SISTEMA", "INSUMO"]; equipo_id: int | None = None; bien_id: int | None = None; descripcion: Largo
class Solucion(M): solucion: Largo | None = None
class PedirTecnico(M): unidad_id: int; requerido_en: AwareDatetime; motivo: Largo
class Asignar(M): tecnico_id: int
class Conteo(M): bien_id: int; contado: Cero
class Revision(M): unidad_id: int; conteo: list[Conteo]; observaciones: Largo | None = None
class Incidencia(M): unidad_id: int; tipo: Texto; descripcion: Largo
class LecturaRFID(M): epcs: Annotated[list[Annotated[str, StringConstraints(to_upper=True, pattern=r"^[0-9A-Fa-f]{24}$")]], Field(max_length=2000)]
class Lector(M): unidad_id: int; nombre: Texto
class Activo(M): activo: bool
class ConteoRfid(M): unidad_id: int; lector_id: int | None = None
class CierreConteo(M): nota: Largo | None = None
class UsuarioNuevo(M):
    usuario: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[A-Za-z0-9._-]{3,40}$")]; nombre: Texto; correo: Texto | None = None
    cedula_profesional: Texto | None = None; perfil: Texto; unidades: list[int] = []; partidas: list[int] = []; clave_temporal: Annotated[str, Field(max_length=200)]
class UsuarioCambio(M):
    nombre: Texto | None = None; perfil: Texto | None = None; unidades: list[int] | None = None; partidas: list[int] | None = None
    activo: bool | None = None; desbloquear: bool = False; quitar_2fa: bool = False; clave_temporal: Annotated[str, Field(max_length=200)] | None = None
class Bien(M): nombre: Texto; precio_unitario: Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)] | None = None; maximo_contrato: Cant | None = None; activo: bool = True
class Procedimiento(M): partida_id: int; clave: Texto; nombre: Texto; area: Texto; activo: bool = True; unidades: dict[int, Cero] = {}
class Paquete(M): bienes: list[Renglon]
class Valor(M): clave: Texto; nombre: Texto; activo: bool = True
class Catalogo(M): clave: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9_]{2,40}$")]; nombre: Texto
class Contrato(M):
    numero: Texto; partida_id: int; contrato_origen_id: int | None = None; fecha_inicio: date; fecha_fin: date
    monto_minimo: Annotated[Decimal, Field(ge=0)] | None = None; monto_maximo: Annotated[Decimal, Field(gt=0)]; activo: bool = True
class PerfilPermisos(M): permisos: list[Texto]; exige_2fa: bool | None = None
