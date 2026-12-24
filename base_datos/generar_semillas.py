"""Genera 02_seguridad.sql y 03_catalogos.sql. Los catálogos salen de los anexos 1.1, 1.2 y del formato económico."""
import json, re, unicodedata
from pathlib import Path
AQUI = Path(__file__).parent
q = lambda v: 'NULL' if v is None else str(v).lower() if isinstance(v, bool) else str(v) if isinstance(v, int) else "'" + str(v).replace("'", "''") + "'"
def filas(tabla, cols, datos):
    return f"INSERT INTO sga.{tabla} ({cols}) VALUES\n" + ",\n".join("(" + ", ".join(q(x) for x in d) + ")" for d in datos) + ";\n"

seg = json.loads((AQUI / 'roles_permisos.json').read_text('utf8'))
sql = "-- Generado por generar_semillas.py a partir de roles_permisos.json\n"
sql += filas('permiso', 'clave, modulo, descripcion', seg['permisos'])
sql += filas('perfil', 'clave, nombre, organizacion, alcance, descripcion, exige_2fa', [[k, p['nombre'], p['organizacion'], p['alcance'], p['descripcion'], k == 'ADMIN_SISTEMA'] for k, p in seg['perfiles'].items()])
sql += filas('perfil_permiso', 'perfil, permiso', [[k, x] for k, p in seg['perfiles'].items() for x in p['permisos']])
sql += filas('flujo', 'entidad, desde, hasta, accion, permiso', seg['flujos'])
(AQUI / '02_seguridad.sql').write_text(sql, 'utf8')

cat = json.loads((AQUI.parent / 'fuente/catalogos_licitacion.json').read_text('utf8'))
PARTIDAS = {1: 'Estado de México', 2: 'Ciudad de México', 3: 'Veracruz', 4: 'Oaxaca', 5: 'San Luis Potosí'}
SIG = {1: 'MEX', 2: 'CMX', 3: 'VER', 4: 'OAX', 5: 'SLP'}
norm = lambda s: re.sub(r'[^A-Z0-9 ]', '', unicodedata.normalize('NFD', s.upper()).encode('ascii', 'ignore').decode())
# Encabezados del Anexo 1.2 → CLUES del Anexo 1.1
PISTAS = {1: {'COSTILLA': 'MCIMB005225', 'AMERICAS': 'MCIMB009203', 'MAXIMILIANO': 'MCIMB003743', 'NICOLAS SAN JUAN': 'MCIMB006946', 'SALVADOR': 'MCIMB000914', 'PERLA': 'MCIMB009215', 'PRETELINI': 'MCIMB006951', 'MATEOS': 'MCIMB009145'},
 2: {'BALBUENA': 'DFIMB002114', 'XOCO': 'DFIMB001822', 'LEGARIA': 'DFIMB002015'},
 3: {'RIO BLANCO': 'VZIMB003870', 'ALTA ESPECIALIDAD DE VERACRUZ': 'VZIMB005533', 'XALAPA': 'VZIMB002342', 'POZA RICA': 'VZIMB003766', 'LUCIO': 'VZIMB002330', 'COATZACOALCOS': 'VZIMB000826'},
 4: {'VALDIVIESO': 'OCIMB000881', 'NINEZ': 'OCIMB001313'}, 5: {'HRAE': 'SPIMB002574', 'HGV': 'SPIMB000240'}}
def clues(p, enc):
    e = norm(enc); m = [c for k, c in PISTAS[p].items() if k in e]
    assert len(m) == 1, (p, enc, m); return m[0]
MIN = {'DE','DEL','LA','LAS','EL','LOS','Y','CON','PARA','POR','O','A','SIN','EN'}
def titulo(s):
    r = []
    for i, w in enumerate(s.split()):
        r.append(w if re.match(r'^(H\.|HRAE|HGV|CD\.)', w) else w.lower() if i and w.upper() in MIN else w[:1].upper() + w[1:].lower() if not w.startswith('(') else w.lower())
    return ' '.join(r)
ERR = {'DE3G': 'DE 3G', 'NEUROCITUGÍA': 'NEUROCIRUGÍA', 'MMALA': 'MALLA', 'PARA CADA INTERSOMÁTICA': 'PARA CAJA INTERSOMÁTICA', 'RADIOFRECUENCUA': 'RADIOFRECUENCIA', 'DISPOSITVO': 'DISPOSITIVO', 'PRESENTACION ': 'PRESENTACIÓN ', 'REGENERACION': 'REGENERACIÓN', 'COLAGENO': 'COLÁGENO', 'VALVULA': 'VÁLVULA', 'DERIVACION': 'DERIVACIÓN', 'PRESION': 'PRESIÓN', 'ESTERIL ': 'ESTÉRIL ', 'QUIRURGICO': 'QUIRÚRGICO', 'BIOLOGICO': 'BIOLÓGICO', 'CATETER': 'CATÉTER', 'FIJACION': 'FIJACIÓN', 'SINTÉTICAA': 'SINTÉTICA'}
def corto(d):
    for a, b in ERR.items(): d = d.replace(a, b)
    d = d[0].upper() + d[1:].lower(); d = re.sub(r'\blcr\b', 'LCR', d); d = re.sub(r'\bpeek\b', 'PEEK', d); d = re.sub(r'\btlif\b', 'TLIF', d); d = d.replace('mayfield', 'Mayfield')
    if len(d) > 95: d = d[:95].rsplit(' ', 1)[0].rstrip(' ,;:.') + '…'
    return d.rstrip(' .')
o = "-- Generado por generar_semillas.py. Fuente: anexos 1.1 y 1.2 y formato de propuesta económica.\n"
o += filas('partida', 'id, nombre', PARTIDAS.items())
o += filas('area_servicio', 'clave, nombre', [['NEURO', 'Neurocirugía'], ['TRAUMA', 'Neurotrauma'], ['ONCO', 'Oncológica'], ['VASC', 'Vascular'], ['COL', 'Columna']])
o += filas('unidad', 'partida_id, clues, nombre, direccion', [[p, c, re.sub(r'\s+', ' ', titulo(n.replace('DR.', 'DR. ').replace('H.G. ', 'HOSPITAL GENERAL '))), d] for p, c, _, n, d in cat['unidades']])
AREA = {'Neurotrauma y Vascular': 'TRAUMA', 'Neurotrauma': 'TRAUMA', 'Oncológica': 'ONCO', 'Vascular': 'VASC', 'Columna': 'COL'}
vistos = {}
for p, _, n, nom, u, c in cat['proc']: vistos.setdefault((p, n), (nom, []))[1].append((u, c))
ff = lambda s: s if not s.isupper() and sum(x.isupper() for x in s) < len(s) * .4 else s[0] + s[1:].lower().replace(' pic', ' PIC').replace('(ecd)', '(ECD)')
o += filas('procedimiento', 'partida_id, clave, nombre, area', [[p, f'{SIG[p]}-P{n:02}', re.sub(r'\bneuronevagador\b', 'neuronavegador', ff(v[0])).replace('Reseccion', 'Resección').replace('Ventriculostomia', 'Ventriculostomía'), AREA.get(v[0], 'NEURO')] for (p, n), v in vistos.items()])
o += "INSERT INTO sga.procedimiento_unidad SELECT p.id, u.id, v.n FROM (VALUES\n" + ",\n".join(f"('{SIG[p]}-P{n:02}', '{clues(p, u)}', {c})" for (p, n), v in vistos.items() for u, c in v[1]) + ") v(pc, uc, n) JOIN sga.procedimiento p ON p.clave = v.pc JOIN sga.unidad u ON u.clues = v.uc;\n"
b = []
for p, n, d, um in cat['bienes']:
    t = um if um in ('SET', 'EQUIPO') else 'INSUMO'
    b.append([p, n, f"{SIG[p]}-{t[0]}{n:03}", corto(d), d, um, t, t == 'EQUIPO' and any(k in d for k in ('NEURONAVEGADOR', 'ASPIRADOR ULTRAS'))])
o += filas('bien', 'partida_id, renglon, clave, nombre, descripcion, unidad_medida, tipo, requiere_autorizacion', b)
# Equipos por instalar, según Anexo 1.2. Marca, modelo y serie se capturan al recibirlos.
eq, k = [], {}
SETS = {s[3].upper() for s in cat['equipos'] if re.match(r'(?i)set |sistema de colocaci', s[3])}
for p, sec, n, nom, u, c in cat['equipos']:
    for _ in range(c):
        k[p] = k.get(p, 0) + 1; t = 'FIJO' if sec == 'fijo' else 'SET' if nom.upper() in SETS else 'LLAMADO'
        eq.append((f'{SIG[p]}-EQ{k[p]:03}', clues(p, u), nom.replace('meyfield', 'Mayfield').replace('mayfield', 'Mayfield').replace('Edoscópica', 'endoscópica').replace('Inlcuye', 'incluye').replace('neurocirugía ', 'neurocirugía'), t))
o += "INSERT INTO sga.equipo (codigo, unidad_id, nombre, tipo) SELECT v.c, u.id, v.n, v.t FROM (VALUES\n" + ",\n".join("(" + ", ".join(q(x) for x in e) + ")" for e in eq) + ") v(c, uc, n, t) JOIN sga.unidad u ON u.clues = v.uc;\n"
o += filas('catalogo', 'clave, nombre', [['DIAGNOSTICO', 'Diagnósticos frecuentes (CIE-10)'], ['INCIDENCIA', 'Tipos de incidencia'], ['DOCUMENTO', 'Tipos de documento'], ['PERSONAL', 'Perfiles de personal']])
o += filas('catalogo_valor', 'catalogo, clave, nombre', [['DIAGNOSTICO', a, n] for a, n in [('S06.5', 'Hemorragia subdural traumática'), ('S06.4', 'Hemorragia epidural'), ('I60.9', 'Hemorragia subaracnoidea, no especificada'), ('I67.1', 'Aneurisma cerebral, sin ruptura'), ('G91.1', 'Hidrocefalia obstructiva'), ('C71.9', 'Tumor maligno del encéfalo, no especificado'), ('D32.0', 'Tumor benigno de las meninges cerebrales'), ('Q75.0', 'Craneosinostosis'), ('Q05.9', 'Espina bífida, no especificada'), ('M50.1', 'Trastorno de disco cervical con radiculopatía'), ('M51.1', 'Trastornos de disco lumbar con radiculopatía')]]
 + [['INCIDENCIA', a, n] for a, n in [('FALTANTE', 'Faltante de insumo'), ('EQUIPO', 'Falla de equipo médico'), ('CALIDAD', 'Desvío de calidad'), ('PERSONAL', 'Personal técnico'), ('SISTEMA', 'Sistema o conectividad'), ('SIN_INC', 'Semana sin incidencias')]]
 + [['DOCUMENTO', a, n] for a, n in [('CEDULA_FIRMADA', 'Cédula de validación firmada'), ('INFORME', 'Informe del procedimiento'), ('ORDEN_SERVICIO', 'Orden de servicio'), ('ANEXO_1_8', 'Anexo 1.8 Entrega, recepción e instalación'), ('INVENTARIO_FIRMADO', 'Inventario semanal firmado'), ('CFDI', 'CFDI / XML'), ('OTRO', 'Otro')]]
 + [['PERSONAL', a, n] for a, n in [('ING_BIO', 'Ingeniero biomédico certificado'), ('TEC_AUX', 'Técnico auxiliar de neurocirugía'), ('NEUROCX', 'Médico neurocirujano'), ('ENF_QX', 'Enfermería quirúrgica')]])
(AQUI / '03_catalogos.sql').write_text(o, 'utf8')
print(len(b), 'bienes', len(eq), 'equipos', len(vistos), 'procedimientos')
