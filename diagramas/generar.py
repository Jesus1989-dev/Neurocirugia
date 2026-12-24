"""Genera "SGA Neurocirugia.drawio" (varias páginas). Roles, estados y tablas salen del mismo origen que el sistema."""
import json, re
from html import escape
from pathlib import Path
AQUI = Path(__file__).parent; SEG = json.loads((AQUI.parent / 'base_datos/roles_permisos.json').read_text('utf8'))
F = 'fontFamily=Helvetica;fontColor=#2b2f36;html=1;whiteSpace=wrap;'
K = {'paso': F + 'rounded=1;arcSize=14;fillColor=#ffffff;strokeColor=#0b7a5e;fontSize=12;', 'sis': F + 'rounded=1;arcSize=14;fillColor=#e5fbf2;strokeColor=#0b7a5e;fontSize=12;', 'dec': F + 'shape=rhombus;perimeter=rhombusPerimeter;fillColor=#fdf0d8;strokeColor=#b07a14;fontSize=11;',
     'ini': F + 'rounded=1;arcSize=50;fillColor=#2b2f36;strokeColor=#2b2f36;fontColor=#ffffff;fontSize=12;fontStyle=1;', 'mal': F + 'rounded=1;arcSize=14;fillColor=#fbe5e8;strokeColor=#a3202f;fontSize=12;', 'doc': F + 'shape=document;boundedLbl=1;fillColor=#ffffff;strokeColor=#575b61;fontSize=12;',
     'bd': F + 'shape=cylinder;boundedLbl=1;fillColor=#2b2f36;strokeColor=#2b2f36;fontColor=#ffffff;fontSize=12;', 'tit': 'text;strokeColor=none;fillColor=none;' + F + 'fontSize=22;fontStyle=1;align=left;verticalAlign=middle;', 'sub': 'text;strokeColor=none;fillColor=none;' + F + 'fontSize=13;fontColor=#575b61;align=left;verticalAlign=top;',
     'carril': F + 'fillColor=#f4f5f7;strokeColor=#cfd1d4;', 'rotulo': F + 'fillColor=#2b2f36;strokeColor=#2b2f36;fontColor=#ffffff;fontStyle=1;fontSize=12;', 'zona': F + 'rounded=1;arcSize=3;dashed=1;fillColor=#fafbfb;strokeColor=#0b7a5e;verticalAlign=top;align=left;spacingLeft=12;spacingTop=6;fontStyle=1;fontSize=12;fontColor=#0b7a5e;',
     'cel': F + 'fillColor=#ffffff;strokeColor=#cfd1d4;fontSize=11;', 'enc': F + 'fillColor=#2b2f36;strokeColor=#cfd1d4;fontColor=#ffffff;fontStyle=1;fontSize=11;', 'si': F + 'fillColor=#d4efe4;strokeColor=#cfd1d4;fontSize=11;', 'par': F + 'fillColor=#ffffff;strokeColor=#cfd1d4;fontSize=11;fontColor=#575b61;', 'izq': F + 'fillColor=#ffffff;strokeColor=#cfd1d4;fontSize=11;align=left;spacingLeft=8;'}
ARISTA = F + 'edgeStyle=orthogonalEdgeStyle;rounded=1;strokeColor=#41454c;fontSize=11;labelBackgroundColor=#ffffff;endArrow=block;endFill=1;'
LADO = {'d': (1, .5), 'i': (0, .5), 's': (.5, 0), 'b': (.5, 1)}


class Pagina:
    def __init__(s, nombre, titulo, sub, w, h): s.n, s.w, s.h, s.c, s.k, s.g = nombre, w, h, [], 0, {}; s.caja('tit', titulo, 30, 18, w - 60, 32); s.caja('sub', sub, 30, 50, w - 60, 36)
    def caja(s, k, t, x, y, w, h, id=None, extra=''):
        s.k += 1; id = id or f'n{s.k}'; s.g[id] = (x, y, w, h)
        s.c.append(f'<mxCell id="{id}" value="{escape(t, True)}" style="{K[k]}{extra}" vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>'); return id
    def une(s, a, b, t='', sale='d', entra='i', pts=(), punteada=False, extra=''):
        s.k += 1; (ex, ey), (nx, ny) = LADO[sale], LADO[entra]; p = ''.join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in pts)
        s.c.append(f'<mxCell id="a{s.k}" value="{escape(t, True)}" style="{ARISTA}exitX={ex};exitY={ey};entryX={nx};entryY={ny};{"dashed=1;" if punteada else ""}{extra}" edge="1" parent="1" source="{a}" target="{b}"><mxGeometry relative="1" as="geometry">' + (f'<Array as="points">{p}</Array>' if p else '') + '</mxGeometry></mxCell>')
    def xml(s, i): return f'<diagram id="p{i}" name="{escape(s.n, True)}"><mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" guides="1" connect="1" arrows="1" page="1" pageWidth="{s.w}" pageHeight="{s.h}" math="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>{"".join(s.c)}</root></mxGraphModel></diagram>'


CW, LH, BW, BH, X0, Y0 = 186, 128, 146, 64, 170, 100
def carriles(nombre, titulo, sub, lanes, cols, nodos, flechas):
    p = Pagina(nombre, titulo, sub, X0 + cols * CW + 40, Y0 + len(lanes) * LH + 30)
    for i, l in enumerate(lanes): p.caja('carril', '', 30, Y0 + i * LH, X0 + cols * CW - 20, LH); p.caja('rotulo', l, 30, Y0 + i * LH, 110, LH)
    for id, l, c, k, t in nodos: p.caja(k, t, int(X0 + c * CW), int(Y0 + l * LH + (LH - (BH + 26 if k == 'dec' else BH)) / 2), BW, BH + 26 if k == 'dec' else BH, id)
    for f in flechas: p.une(*f[:2], **(f[2] if len(f) > 2 else {}))
    return p

P = []
# 1 ─ Mapa general
p = Pagina('1 Mapa general', 'Mapa general del sistema', 'Cómo se conectan los módulos, según la reunión y la ficha «Software de gestión administrativa» del Anexo 1.3.', 1180, 640); P.append(p)
B = lambda k, t, c, r, id, w=190: p.caja(k, t, 40 + c * 280, 120 + r * 130, w, 74, id)
B('paso', '<b>Requisición y compra</b><br>Catálogo licitado, lote y caducidad', 0, 0, 'req'); B('paso', '<b>Almacén</b><br>Pieza única con QR y RFID, PEPS / PCPS', 1, 0, 'alm'); B('paso', '<b>Cirugía</b><br>Solicitud, acuse, surtido y uso', 2, 0, 'cir'); B('paso', '<b>Conciliación</b><br>Usado, devuelto o contaminado', 3, 0, 'con')
B('paso', '<b>Equipo médico</b><br>Bitácora y mantenimientos', 0, 1.35, 'equ'); B('paso', '<b>Mesa de ayuda 24/7</b><br>Reportes con plazo de 12 horas', 1, 1.35, 'mes'); B('sis', '<b>Presupuesto</b><br>Se descuenta por cédula', 2, 1.35, 'pre'); B('doc', '<b>Cédula de validación</b><br>Solo lo realmente usado', 3, 1.35, 'ced')
B('sis', '<b>Seguridad</b><br>12 perfiles, alcance y bitácora', 0, 2.7, 'seg'); B('paso', '<b>Revisión semanal</b><br>Inventario e incidencias', 1, 2.7, 'sem'); B('sis', '<b>Tablero y reportes</b><br>PDF, Excel y tiempo real', 2, 2.7, 'tab'); B('paso', '<b>Corte mensual</b><br>Una factura por unidad', 3, 2.7, 'cor')
p.une('req', 'alm', 'entrada'); p.une('alm', 'cir', 'aparta y surte'); p.une('cir', 'con', 'termina'); p.une('con', 'alm', 'piezas devueltas', 's', 's', [(975, 98), (415, 98)], True); p.une('con', 'ced', '', 'b', 's'); p.une('ced', 'pre', 'descuenta', 'i', 'd'); p.une('ced', 'cor', '', 'b', 's'); p.une('pre', 'tab', '', 'b', 's'); p.une('equ', 'mes', 'falla'); p.une('mes', 'sem', 'incidencia', 'b', 's'); p.une('sem', 'tab')

# 2 ─ Abasto
P.append(carriles('2 Abasto e inventario', 'Abasto: de la petición al almacén', 'Nadie autoriza, compra o recibe lo que él mismo pidió o compró. Solo se pide lo que está en el catálogo licitado. Lo que llega sin requisición entra directo con «Registrar entrada».', ['Técnico<br>auxiliar', 'Coordinador<br>estatal', 'Compras', 'Almacén', 'Sistema'], 7,
 [('i', 0, 0, 'ini', 'Existencias bajas o cirugía sin stock'), ('a', 0, 1, 'paso', 'Elige insumos del catálogo y cantidad'), ('b', 4, 1, 'sis', 'Valida partida y máximo del contrato'), ('c', 1, 2, 'dec', '¿Autoriza?'), ('r', 0, 2, 'mal', 'Requisición rechazada con motivo'), ('d', 2, 3, 'paso', 'Compra y captura lote, marca, registro y caducidad'), ('e', 3, 4, 'paso', 'Cuenta y coteja contra la compra'), ('f', 4, 4, 'sis', 'Exige motivo si falta algo o caduca en menos de 12 meses'), ('g', 4, 5, 'sis', 'Crea una fila por pieza con código QR y EPC'), ('h', 3, 5, 'paso', 'Imprime y pega etiqueta QR / RFID'), ('z', 3, 6, 'ini', 'Pieza disponible y rastreable')],
 [('i', 'a'), ('a', 'b', {'sale': 'b', 'entra': 's'}), ('b', 'c', {'entra': 'b', 'sale': 'd'}), ('c', 'r', {'t': 'No', 'sale': 's', 'entra': 'b'}), ('c', 'd', {'t': 'Sí'}), ('d', 'e'), ('e', 'f', {'sale': 'b', 'entra': 's'}), ('f', 'g'), ('g', 'h', {'sale': 's', 'entra': 'b'}), ('h', 'z')]))
# 3 ─ Cirugía
P.append(carriles('3 Cirugía', 'Cirugía: de la solicitud a la conciliación', 'Programada: sin material completo no se programa. Urgencia: sigue con lo disponible y deja incidencia automática.', ['Médico<br>tratante', 'Sistema', 'Supervisor<br>del contrato', 'Técnico<br>auxiliar', 'Almacén'], 10,
 [('i', 0, 0, 'ini', 'Paciente requiere cirugía'), ('a', 0, 1, 'paso', 'Registra paciente y elige procedimiento licitado'), ('b', 1, 1, 'sis', 'Precarga el paquete y muestra existencias'), ('c', 0, 2, 'paso', 'Ajusta cantidades o agrega insumos'), ('d', 1, 2, 'dec', '¿Hay stock?'), ('m', 1, 3, 'mal', 'Queda en espera y alerta'), ('e', 2, 3, 'paso', 'Autoriza neuronavegador o aspirador'), ('f', 3, 3, 'paso', 'Firma el acuse de la solicitud'), ('g', 3, 4, 'paso', 'Escanea y entrega material en sala'), ('h', 3, 5, 'paso', 'Asiste la cirugía; escanea piezas extra'), ('j', 3, 6, 'paso', 'Marca cada pieza: usada, devuelta o contaminada'), ('k', 1, 7, 'dec', '¿Hay piezas por devolver?'), ('l', 4, 7, 'paso', 'Escanea lo que regresa (otra persona)'), ('n', 1, 8, 'sis', 'Suma al inventario y cierra la conciliación'), ('z', 1, 9, 'ini', 'Se habilita la cédula')],
 [('i', 'a'), ('a', 'b', {'sale': 'b', 'entra': 's'}), ('b', 'c'), ('c', 'd', {'sale': 'b', 'entra': 's'}), ('d', 'm', {'t': 'No'}), ('d', 'e', {'t': 'Sí', 'sale': 'b', 'entra': 'i'}), ('e', 'f', {'sale': 'b', 'entra': 's'}), ('f', 'g'), ('g', 'h'), ('h', 'j'), ('j', 'k', {'sale': 's', 'entra': 'i'}), ('k', 'n', {'t': 'No'}), ('k', 'l', {'t': 'Sí', 'sale': 'b', 'entra': 's'}), ('l', 'n', {'sale': 'd', 'entra': 'b'}), ('n', 'z')]))
# 4 ─ Cédula
P.append(carriles('4 Cédula y facturación', 'Cédula de validación y factura mensual', 'El presupuesto se descuenta al generar la cédula. La factura es mensual y por unidad médica, en los primeros 5 días hábiles.', ['Sistema', 'Técnico<br>auxiliar', 'Dirección<br>y médico', 'Supervisor<br>del contrato', 'Facturación'], 8,
 [('i', 0, 0, 'ini', 'Material conciliado'), ('a', 1, 1, 'paso', 'Genera la cédula'), ('b', 0, 1, 'sis', 'Congela precios y revisa presupuesto disponible'), ('c', 0, 2, 'dec', '¿Alcanza?'), ('m', 0, 3, 'mal', 'Se detiene y avisa del rebase'), ('d', 1, 3, 'doc', 'Imprime la cédula en PDF'), ('e', 2, 4, 'paso', 'Firmas autógrafas y sello'), ('f', 1, 5, 'paso', 'Sube la cédula escaneada'), ('g', 3, 5, 'dec', '¿Correcta?'), ('h', 4, 6, 'paso', 'Crea el corte mensual por unidad'), ('z', 4, 7, 'ini', 'CFDI + cédulas de respaldo')],
 [('i', 'a', {'sale': 'b', 'entra': 'i'}), ('a', 'b', {'sale': 's', 'entra': 'b'}), ('b', 'c'), ('c', 'm', {'t': 'No'}), ('c', 'd', {'t': 'Sí', 'sale': 'b', 'entra': 'i'}), ('d', 'e', {'sale': 'b', 'entra': 'i'}), ('e', 'f', {'sale': 'd', 'entra': 'i'}), ('f', 'g', {'sale': 'b', 'entra': 's'}), ('g', 'f', {'t': 'Corregir', 'sale': 'd', 'entra': 'd', 'pts': [(1286, 548), (1286, 292)]}), ('g', 'h', {'t': 'Validada', 'sale': 'b', 'entra': 'i'}), ('h', 'z')]))
# 5 ─ Equipos
P.append(carriles('5 Equipo y mesa de ayuda', 'Equipo médico y mesa de ayuda 24/7', 'Correctivo en 12 horas máximo. Con 3 fallas en 30 días el equipo debe sustituirse.', ['Unidad<br>médica', 'Sistema', 'Ingeniero<br>biomédico', 'Supervisor<br>del contrato'], 7,
 [('i', 2, 0, 'ini', 'Equipo llega a la unidad'), ('a', 2, 1, 'paso', 'Captura marca, modelo, serie, año e instala'), ('b', 3, 1, 'doc', 'Firma Anexo 1.8 y se sube al sistema'), ('c', 1, 1, 'sis', 'Rechaza equipos de más de 5 años; emite etiqueta QR'), ('d', 2, 2, 'paso', 'Programa preventivos del año'), ('e', 1, 2, 'sis', 'Avisa 7 días antes'), ('f', 0, 3, 'paso', 'Reporta una falla'), ('g', 1, 3, 'sis', 'Asigna folio y límite de 12 horas'), ('h', 1, 4, 'dec', '¿3 fallas en 30 días?'), ('j', 2, 5, 'paso', 'Repara con piezas originales'), ('k', 1, 5, 'mal', 'Sustituir equipo'), ('l', 3, 5, 'doc', 'Firma la orden de servicio'), ('z', 2, 6, 'ini', 'Equipo operativo')],
 [('i', 'a'), ('a', 'b', {'sale': 'b', 'entra': 's'}), ('a', 'c', {'sale': 's', 'entra': 'b'}), ('a', 'd'), ('d', 'e', {'sale': 's', 'entra': 'b'}), ('f', 'g', {'sale': 'b', 'entra': 's'}), ('g', 'h'), ('h', 'k', {'t': 'Sí'}), ('h', 'j', {'t': 'No', 'sale': 'b', 'entra': 'i'}), ('j', 'l', {'sale': 'b', 'entra': 's'}), ('j', 'z'), ('k', 'z', {'sale': 'd', 'entra': 's'})]))
# 6 ─ Estados (de la tabla flujo)
p = Pagina('6 Estados', 'Estados de cada documento', 'Así están configurados en la tabla «flujo» de la base. Cada flecha pide un permiso, que se puede cambiar sin reprogramar.', 1740, 700); P.append(p)
PERM = {}
for k, v in SEG['perfiles'].items():
    for x in v['permisos']: PERM.setdefault(x, []).append(v['nombre'])
nom = lambda e: e.replace('_', ' ').capitalize().replace('cedula', 'cédula').replace('cirugia', 'cirugía')
def estados(ent, tit, y, orden, extra):
    p.caja('sub', f'<b>{tit}</b>', 30, y - 34, 400, 22); W, S = 128, 218
    for i, e in enumerate(orden): p.caja('ini' if i == len(orden) - 1 else 'paso', nom(e), 30 + i * S, y, W, 46, f'{ent}_{e}')
    for e, i, dy in extra: p.caja('mal', nom(e), 30 + i * S, y + dy, W, 46, f'{ent}_{e}')
    for en, a, b, acc, per in SEG['flujos']:
        if en != ent: continue
        ia, ib = (orden.index(x) if x in orden else None for x in (a, b)); t = acc
        if ia is not None and ib == ia + 1: p.une(f'{ent}_{a}', f'{ent}_{b}', t.replace(' ', '<br>', 1))
        elif ib is None:
            j = next(x for x in extra if x[0] == b); p.une(f'{ent}_{a}', f'{ent}_{b}', '' if ent == 'solicitud' else t, 'b', 's' if j[1] == ia else ('i' if j[1] > ia else 'd'))
        elif ib > ia: xa, xb = 30 + ia * S + 64, 30 + ib * S + 64; p.une(f'{ent}_{a}', f'{ent}_{b}', t, 's', 's', [(xa, y - 26), (xb, y - 26)])
        else: xa, xb = 30 + ia * S + 64, 30 + ib * S + 64; p.une(f'{ent}_{a}', f'{ent}_{b}', t, 'b', 'b', [(xa, y + 76), (xb, y + 76)])
estados('solicitud', 'Solicitud de cirugía', 160, ['SIN_STOCK', 'POR_ACUSAR', 'PROGRAMADA', 'EN_CIRUGIA', 'POR_CONCILIAR', 'POR_DEVOLVER', 'CONCILIADA', 'CON_CEDULA'], [('CANCELADA', 1, 100)])
estados('requisicion', 'Requisición', 370, ['ENVIADA', 'AUTORIZADA', 'COMPRADA', 'RECIBIDA'], [('RECHAZADA', 0, 90)]); estados('cedula', 'Cédula de validación', 580, ['GENERADA', 'FIRMADA', 'VALIDADA', 'EN_CORTE'], [])
p.caja('sub', '<b>Reporte de mesa de ayuda</b>', 1120, 336, 400, 22)
for i, (e, k) in enumerate((('ABIERTO', 'paso'), ('EN_ATENCION', 'paso'), ('CERRADO', 'ini'))): p.caja(k, nom(e).replace('atencion', 'atención'), 1120 + i * 218, 370, 128, 46, 'tk' + e)
p.une('tkABIERTO', 'tkEN_ATENCION', 'Tomar<br>reporte'); p.une('tkEN_ATENCION', 'tkCERRADO', 'Cerrar<br>reporte')
# 7 ─ Roles
mods = list(dict.fromkeys(m for _, m, _ in SEG['permisos'])); perf = SEG['perfiles']; CA, FA = 132, 44
p = Pagina('7 Roles y perfiles', 'Roles y perfiles', 'Qué hace cada perfil en cada módulo. Verde: opera. Blanco: solo consulta. El alcance limita las unidades médicas que puede ver.', 60 + 190 + 90 + CA * len(mods), 170 + FA * (len(perf) + 1)+ 60 - 44); P.append(p); y = 100
for j, t in enumerate(['Perfil', 'Alcance'] + mods): p.caja('enc', t, 30 + (0 if j == 0 else 190 if j == 1 else 280 + (j - 2) * CA), y, 190 if j == 0 else 90 if j == 1 else CA, FA)
VER = ('.ver',); CORTO = {'reporte.exportar': 'descarga', 'cirugia.solicitar': 'solicita', 'cirugia.acusar': 'acusa', 'cirugia.surtir': 'surte y concilia', 'equipo_llamado.autorizar': 'autoriza equipo', 'tecnico.solicitar': 'pide técnico', 'tecnico.asignar': 'asigna técnico', 'cedula.generar': 'genera', 'cedula.validar': 'valida', 'factura.gestionar': 'corte mensual', 'requisicion.crear': 'pide', 'requisicion.autorizar': 'autoriza', 'compra.gestionar': 'compra', 'almacen.recibir': 'recibe', 'almacen.devolucion': 'confirma devolución', 'almacen.trasladar': 'traslada', 'almacen.parametros': 'mínimos', 'inventario.revisar': 'cuenta', 'inventario.validar': 'valida', 'incidencia.registrar': 'incidencias', 'equipo.gestionar': 'instala y mantiene', 'ticket.crear': 'reporta', 'ticket.atender': 'atiende', 'catalogo.editar': 'catálogos', 'contrato.editar': 'contratos', 'usuario.gestionar': 'usuarios', 'bitacora.ver': 'bitácora'}
for org, tit in (('PROVEEDOR', 'Zagapharm (proveedor)'), ('ORGANISMO', 'IMSS-BIENESTAR (organismo)')):
    y += FA; p.caja('rotulo', tit, 30, y, 280 + CA * len(mods), 30, extra='align=left;spacingLeft=10;'); y -= FA - 30
    for k, v in perf.items():
        if v['organizacion'] != org: continue
        y += FA; p.caja('izq', f"<b>{v['nombre']}</b>", 30, y, 190, FA); p.caja('cel', {'UNIDAD': 'Su unidad', 'PARTIDA': 'Su partida', 'GLOBAL': 'Todo'}[v['alcance']], 220, y, 90, FA)
        for j, m in enumerate(mods):
            ps = [c for c, mm, _ in SEG['permisos'] if mm == m and c in v['permisos']]; ac = [CORTO[c] for c in ps if c in CORTO]; solo = not ac or ac == ['reporta'] and False
            p.caja('si' if ac else 'par', ', '.join(ac).capitalize() if ac else 'Consulta' if ps else '—', 310 + j * CA, y, CA, FA)
for f in range(len(p.c)):                                                     # la columna de alcance empieza en 220
    p.c[f] = p.c[f].replace('x="190" y="100"', 'x="220" y="100"')
for j in range(len(mods)): p.c = [c.replace(f'x="{280 + j * CA}" y="100"', f'x="{310 + j * CA}" y="100"') for c in p.c]
# 8 ─ Arquitectura
p = Pagina('8 Arquitectura', 'Arquitectura', 'Portal web responsivo en la nube. Frontend TypeScript y HTML5, backend Python y base PostgreSQL.', 1240, 600); P.append(p)
p.caja('zona', 'Unidad médica (21) y nivel central (10 estaciones)', 30, 110, 330, 440); p.caja('zona', 'Nube, administrada por Zagapharm', 440, 110, 770, 440)
p.caja('paso', '<b>PC de escritorio</b><br>Navegador + lector QR de mano', 60, 160, 270, 64, 'pc'); p.caja('paso', '<b>Teléfono o tableta</b><br>Navegador + cámara para QR', 60, 256, 270, 64, 'tel'); p.caja('paso', '<b>Lector UHF 902 a 928 MHz</b><br>EPC Gen 2 + puente en la PC del almacén', 60, 352, 270, 64, 'rf'); p.caja('paso', '<b>Impresora térmica RFID</b><br>Etiqueta de 50 × 30 mm y grabado del chip', 60, 448, 270, 64, 'imp')
p.caja('sis', '<b>Nginx</b><br>HTTPS forzado, TLS 1.2 / 1.3, certificado EV RSA 2048', 480, 230, 200, 100, 'ngx'); p.caja('paso', '<b>Frontend</b><br>TypeScript, React, HTML5', 760, 160, 190, 70, 'fe'); p.caja('paso', '<b>API REST</b><br>Python, FastAPI, servicios orientados a objetos', 760, 300, 190, 90, 'api')
p.caja('bd', '<b>PostgreSQL 16</b><br>48 tablas<br>bitácora inmutable', 1020, 280, 150, 130, 'db'); p.caja('doc', '<b>Expediente digital</b><br>Archivos con huella SHA-256', 1010, 440, 170, 80, 'arc'); p.caja('sis', '<b>Respaldos</b><br>respaldo.sh, programado a diario', 1010, 160, 170, 60, 'res')
p.une('pc', 'ngx', 'HTTPS', pts=[(400, 192), (400, 265)], extra='entryY=0.35;'); p.une('tel', 'ngx', '', extra='entryY=0.58;', pts=[(420, 288)]); p.une('rf', 'ngx', 'Llave por lector', pts=[(400, 384), (400, 312)], extra='entryY=0.82;'); p.une('imp', 'pc', '', 'i', 'i', [(44, 480), (44, 192)], True); p.une('ngx', 'fe', pts=[(720, 280), (720, 195)]); p.une('ngx', 'api', pts=[(720, 280), (720, 345)]); p.une('api', 'db'); p.une('api', 'arc', '', 'b', 'i', [(855, 480)]); p.une('db', 'res', '', 's', 'b')
# 9 ─ Modelo de datos (del esquema SQL)
sql = (AQUI.parent / 'base_datos/01_esquema.sql').read_text('utf8'); T = {}
for bloque in sql.split('CREATE TABLE ')[1:]:                              # cada tabla termina en la primera línea que cierra con );
    n, cuerpo = bloque.split(' (', 1); T[n] = re.split(r'\);[ \t]*(?:--[^\n]*)?\n', cuerpo, maxsplit=1)[0]
def cols(t):
    b = re.sub(r'--[^\n]*', '', T[t]); r, d, a = [], 0, ''
    for ch in b:
        d += (ch == '(') - (ch == ')')
        if ch == ',' and not d: r.append(a); a = ''
        else: a += ch
    out = []
    for c in map(str.strip, r + [a]):
        m = re.match(r'([a-z_0-9]+) (bigint|int|smallint|text|boolean|date|timestamptz|numeric|jsonb)', c)
        if m: out.append((m[1], m[2], 'PK' if 'PRIMARY KEY' in c else 'FK' if 'REFERENCES' in c else '', (re.search(r'REFERENCES (\w+)', c) or [0, ''])[1]))
    return out
GR = [('Contrato y unidades', ['partida', 'contrato', 'unidad', 'usuario', 'usuario_alcance']), ('Catálogos', ['bien', 'procedimiento', 'paquete_bien', 'stock_parametro']), ('Abasto', ['requisicion', 'requisicion_detalle', 'compra', 'lote']), ('Inventario', ['pieza', 'movimiento', 'traslado', 'traslado_pieza']), ('Cirugía', ['paciente', 'solicitud', 'solicitud_bien']), ('Cobro', ['cedula', 'cedula_detalle', 'corte']), ('Equipo', ['equipo', 'mantenimiento', 'ticket', 'solicitud_equipo'])]
p = Pagina('9 Modelo de datos', 'Modelo de datos (tablas principales)', f'{len(T)} tablas en total. Las llaves foráneas indican a qué tabla apuntan. Se omiten sesiones, catálogos simples, lectores y bitácora.', 60 + 262 * len(GR), 880); P.append(p)
for i, (g, ts) in enumerate(GR):
    x, y = 30 + i * 262, 100; p.caja('rotulo', g, x, y, 240, 28); y += 40
    for t in ts:
        cs = cols(t); vis = [c for c in cs if c[2]] + [c for c in cs if not c[2]]; vis = vis[:11]; h = 26 + 15 * len(vis) + (15 if len(cs) > len(vis) else 0) + 8
        filas = '<br>'.join((f'<b>{c[0]}</b> · llave' if c[2] == 'PK' else f'<font color="#0b7a5e">{c[0]} → {c[3]}</font>' if c[2] == 'FK' else f'{c[0]}') for c in vis) + (f'<br><i>y {len(cs) - len(vis)} más</i>' if len(cs) > len(vis) else '')
        p.caja('enc', t, x, y, 240, 26); p.caja('izq', filas, x, y + 26, 240, h - 26, extra='verticalAlign=top;spacingTop=2;'); y += h + 14
    p.h = max(p.h, y + 20)
# 10 ─ RFID
P.append(carriles('10 RFID', 'RFID: etiquetar, leer y contar', 'La antena solo informa. Ninguna pieza se mueve hasta que una persona revisa y confirma. El conteo no modifica el inventario.', ['Almacén', 'Antena UHF<br>y puente', 'Sistema', 'Técnico<br>auxiliar', 'Supervisor<br>del contrato'], 8,
 [('i', 0, 0, 'ini', 'Entrada de mercancía'), ('a', 0, 1, 'paso', 'Imprime la etiqueta; la impresora graba el EPC en el chip'), ('b', 1, 2, 'paso', 'Lee varias etiquetas a la vez y las envía por HTTPS'), ('c', 2, 2, 'sis', 'Reconoce la antena por su llave y cada pieza por su EPC'), ('d', 2, 3, 'dec', '¿Para qué se lee?'), ('e', 3, 3, 'paso', 'Surtir: revisa y confirma lo que entra a sala'), ('f', 0, 3, 'paso', 'Devolución o traslado: revisa y confirma'), ('g', 2, 4, 'sis', 'Conteo: compara leído contra existencias'), ('h', 2, 5, 'dec', '¿Coincide?'), ('j', 3, 6, 'paso', 'Busca, confirma con QR y explica la diferencia'), ('k', 2, 6, 'sis', 'Cierra el conteo; si faltan piezas crea una incidencia'), ('l', 3, 7, 'paso', 'Usa el conteo en la revisión semanal'), ('z', 4, 7, 'ini', 'Valida la suficiencia')],
 [('i', 'a'), ('a', 'b', {'sale': 'd', 'entra': 's'}), ('b', 'c', {'sale': 'b', 'entra': 's'}), ('c', 'd'), ('d', 'e', {'t': 'Cirugía', 'sale': 'b', 'entra': 's'}), ('d', 'f', {'t': 'Almacén', 'sale': 's', 'entra': 'b'}), ('d', 'g', {'t': 'Conteo'}), ('g', 'h'), ('h', 'k', {'t': 'Sí'}), ('h', 'j', {'t': 'No', 'sale': 'b', 'entra': 'i'}), ('j', 'k', {'sale': 's', 'entra': 'b'}), ('k', 'l', {'sale': 'd', 'entra': 's'}), ('l', 'z', {'sale': 'b', 'entra': 's'})]))
xml = '<mxfile host="app.diagrams.net" type="device">' + ''.join(p.xml(i) for i, p in enumerate(P, 1)) + '</mxfile>'
(AQUI / 'SGA Neurocirugia.drawio').write_text(xml, 'utf8'); print(len(P), 'páginas', len(T), 'tablas')
