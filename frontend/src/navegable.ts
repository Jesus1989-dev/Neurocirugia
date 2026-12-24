/** Versión navegable: responde en el navegador con datos ficticios grabados del sistema real. No usa servidor ni guarda nada. */
import type { Fila } from './api'
declare global { interface Window { SGA_DATOS: { r: Record<string, Record<string, string>>; c: Record<string, any> }; SGA_IMG: Record<string, string> } }
const D = window.SGA_DATOS, SLP = 20, ahora = () => new Date().toISOString(), copia = <T,>(x: T): T => structuredClone(x)
const CIR: Fila[] = copia(D.c.CIR), PZ: Fila[] = copia(D.c.PZ), PAC: Fila[] = copia(D.c.PAC), TR: Record<string, Fila> = copia(D.c.TR), CED: Fila[] = [], TK: Fila[] = [], ENT: Fila[] = []
const EST: Record<string, string> = {}; let rol = 'medico', nCir = 169, nCed = 164
const ROLES: [string, string][] = [['medico', 'Médico tratante'], ['tecnico', 'Técnico auxiliar'], ['almacen', 'Almacén'], ['supervisor', 'Supervisor del contrato'], ['coordinador', 'Coordinador estatal'], ['compras', 'Compras'], ['biomedico', 'Ingeniero biomédico'], ['facturacion', 'Facturación'], ['contrato', 'Administrador del contrato'], ['direccion', 'Dirección de la unidad'], ['administrador', 'Administrador del sistema'], ['auditor', 'Auditor']]
class Falla extends Error { constructor(m: string, public codigo = 409) { super(m) } }
const grab = (u: string, r = rol) => { const h = D.r[r][u]; return h ? copia(D.c[h]) : undefined }
const yo = () => grab('/yo') as Fila, cat = () => grab('/catalogos', 'administrador') as Fila, quien = () => yo().nombre as string
const cir = (id: number) => { const c = CIR.find(x => x.id === id); if (!c) throw new Falla('En la muestra solo se abre el detalle de las cirugías del Hospital Dr. Ignacio Morones Prieto', 404); return c }
const hist = (c: Fila, a: string) => c.historia.push({ accion: a, usuario: quien(), creado_en: ahora() })
const pieza = (cod: string) => { const p = PZ.find(x => x.codigo === cod || x.epc === cod); if (!p) throw new Falla(`El código ${cod} no existe en el inventario`, 404); return p }
function mover(p: Fila, estado: string, tipo: string, c?: Fila, nota?: string) {
  p.estado = estado; p.solicitud = estado === 'DISPONIBLE' ? null : c?.folio; const t = TR[p.codigo] ??= { ...p, unidad: 'Hospital Regional de Alta Especialidad Dr. Ignacio Morones Prieto', compra: 'OC-2026-00020', requisicion: 'REQ-2026-00020', proveedor: 'Proveedor Demostración, S.A. de C.V.', movimientos: [{ tipo: 'ENTRADA', referencia: 'OC-2026-00020', usuario: 'Luisa Demo', creado_en: p.entrada_en }] }
  t.estado = estado; t.movimientos.push({ tipo, referencia: c?.folio, nota, usuario: quien(), creado_en: ahora() }); t.cirugia = estado === 'DISPONIBLE' || !c ? null : { id: c.id, folio: c.folio, paciente: c.paciente, expediente: c.expediente }
  if (!c) return
  c.piezas = c.piezas.filter((x: Fila) => x.codigo !== p.codigo); if (estado !== 'DISPONIBLE') c.piezas.push({ codigo: p.codigo, epc: p.epc, estado, bien_id: p.bien_id, nombre: p.nombre, lote: p.lote, caducidad: p.caducidad })
  for (const b of c.bienes) { b.piezas = {}; for (const x of c.piezas) if (x.bien_id === b.bien_id) b.piezas[x.estado] = (b.piezas[x.estado] ?? 0) + 1 }
}
const libres = (b: number) => PZ.filter(p => p.bien_id === b && p.estado === 'DISPONIBLE').sort((a, z) => (a.caducidad ?? '9').localeCompare(z.caducidad ?? '9') || a.id - z.id)
function apartar(c: Fila) {
  const urg = c.tipo === 'URGENCIA', falta: Fila[] = [], toma: Fila[] = []
  for (const b of c.bienes.filter((x: Fila) => x.tipo === 'INSUMO')) { const l = libres(b.bien_id).slice(0, b.cantidad); toma.push(...l); if (l.length < b.cantidad) falta.push({ nombre: b.nombre, falta: b.cantidad - l.length }) }
  if (falta.length && !urg) { c.estado = 'SIN_STOCK'; return falta }
  toma.forEach(p => mover(p, 'RESERVADA', 'RESERVA', c)); c.estado = 'POR_ACUSAR'; hist(c, 'Apartar material'); return falta
}
const PASO: Record<string, [string, string, string]> = { acusar: ['POR_ACUSAR', 'PROGRAMADA', 'Firmar acuse'], iniciar: ['PROGRAMADA', 'EN_CIRUGIA', 'Iniciar cirugía'], terminar: ['EN_CIRUGIA', 'POR_CONCILIAR', 'Terminar cirugía'] }

function accion(id: number, a: string, d: Fila, extra?: string): any {
  const c = cir(id)
  if (a === 'reintentar') return { faltantes: apartar(c), estado: c.estado }
  if (a === 'cancelar') { PZ.filter(p => p.solicitud === c.folio && p.estado === 'RESERVADA').forEach(p => mover(p, 'DISPONIBLE', 'LIBERACION', c)); c.estado = 'CANCELADA'; c.motivo_cancelacion = d.motivo; hist(c, 'Cancelar'); return {} }
  if (a === 'autorizar') { const b = c.bienes.find((x: Fila) => x.bien_id === Number(extra)); b.autorizo = quien(); hist(c, 'Autorizó equipo a llamado'); return {} }
  if (a === 'surtir') { for (const cod of d.codigos) { const p = pieza(cod); if (p.estado === 'RESERVADA' && p.solicitud === c.folio) mover(p, 'EN_SALA', 'SALIDA_A_SALA', c); else if (p.estado === 'DISPONIBLE' && c.estado === 'EN_CIRUGIA') { const b = c.bienes.find((x: Fila) => x.bien_id === p.bien_id); if (b) b.cantidad++; else c.bienes.push({ bien_id: p.bien_id, clave: p.clave, nombre: p.nombre, tipo: 'INSUMO', unidad_medida: 'PIEZA', origen: 'TRANSOPERATORIO', cantidad: 1, piezas: {} }); mover(p, 'EN_SALA', 'SALIDA_A_SALA', c, 'Agregada durante la cirugía') } else throw new Falla(p.estado === 'DISPONIBLE' ? `${p.nombre} no está en la solicitud o ya se surtió completo` : `La pieza ${p.codigo} no se puede surtir`) } return {} }
  if (a === 'conciliar') {
    for (const x of d.piezas) { if (x.destino === 'CONTAMINADA' && !x.nota) throw new Falla(`Explica qué pasó con la pieza contaminada ${x.codigo}`, 422); const [e, t] = ({ USADA: ['CONSUMIDA', 'CONSUMO'], DEVUELTA: ['EN_DEVOLUCION', 'DEVOLUCION_DECLARADA'], CONTAMINADA: ['CONTAMINADA', 'MERMA_EN_SALA'] } as Record<string, string[]>)[x.destino]; mover(pieza(x.codigo), e, t, c, x.nota) }
    for (const x of d.equipos) c.bienes.find((b: Fila) => b.bien_id === x.bien_id).usado = x.usado
    const n = d.piezas.filter((x: Fila) => x.destino === 'DEVUELTA').length; c.estado = n ? 'POR_DEVOLVER' : 'CONCILIADA'; hist(c, n ? 'Conciliar con devoluciones' : 'Conciliar sin devoluciones'); return {}
  }
  if (a === 'cedula') {
    if (c.estado !== 'CONCILIADA') throw new Falla('Primero hay que conciliar el material')
    const pr = Object.fromEntries(cat().bienes.map((b: Fila) => [b.id, Number(b.precio_unitario)])); const total = c.piezas.filter((p: Fila) => p.estado === 'CONSUMIDA').reduce((s: number, p: Fila) => s + pr[p.bien_id], 0) + c.bienes.filter((b: Fila) => b.tipo !== 'INSUMO' && b.usado && (!b.requiere_autorizacion || b.autorizo)).reduce((s: number, b: Fila) => s + pr[b.bien_id] * b.cantidad, 0)
    const k = { id: ++nCed + 1000, folio: `CED-2026-${String(nCed).padStart(5, '0')}`, estado: 'GENERADA', subtotal: total, solicitud_id: c.id, solicitud: c.folio, fecha_cirugia: c.fecha_cirugia, paciente: c.paciente, unidad: c.unidad, unidad_id: SLP }
    CED.unshift(k); Object.assign(c, { estado: 'CON_CEDULA', cedula_id: k.id, cedula: k.folio, cedula_estado: k.estado }); hist(c, 'Generar cédula'); return k
  }
  const [de, hasta, n] = PASO[a]; if (c.estado !== de) throw new Falla('La solicitud no admite este paso')
  if (a === 'acusar' && c.tipo === 'PROGRAMADA') { const f = c.bienes.filter((b: Fila) => b.requiere_autorizacion && !b.autorizo); if (f.length) throw new Falla('Falta que el supervisor autorice: ' + f.map((b: Fila) => b.nombre).join(', ')) }
  c.estado = hasta; if (a === 'acusar') c.tecnico = quien(); hist(c, n); return {}
}

function crear(d: Fila) {
  const k = cat(), pr = k.procedimientos.find((p: Fila) => p.id === d.procedimiento_id), pa = PAC.find(p => p.id === d.paciente_id)!, pq = new Set(pr.paquete.map((x: Fila) => x.bien_id)); const n = ++nCir
  const c: Fila = { id: n + 1000, folio: `CIR-2026-${String(n).padStart(5, '0')}`, tipo: d.tipo, unidad_id: SLP, unidad: 'Hospital Regional de Alta Especialidad Dr. Ignacio Morones Prieto', paciente: pa.nombre_completo, expediente: pa.expediente, edad: Math.floor((Date.now() - +new Date(pa.fecha_nacimiento)) / 31557600000), procedimiento: pr.nombre, diagnostico_clave: d.diagnostico_clave, diagnostico: d.diagnostico, fecha_cirugia: d.fecha_cirugia, sala: d.sala, medico: quien(), historia: [], piezas: [],
    bienes: d.bienes.map((x: Fila) => { const b = k.bienes.find((y: Fila) => y.id === x.bien_id); return { bien_id: b.id, clave: b.clave, nombre: b.nombre, tipo: b.tipo, unidad_medida: b.unidad_medida, requiere_autorizacion: b.requiere_autorizacion, cantidad: x.cantidad, origen: pq.has(b.id) ? 'PAQUETE' : 'ADICIONAL', piezas: {} } }) }
  hist(c, 'Solicitó cirugía'); CIR.unshift(c); return { id: c.id, folio: c.folio, faltantes: apartar(c) }
}

/* Antena simulada: las etiquetas aparecen poco a poco, dos no se leen nunca y una está donde no debe. */
const CON: Fila[] = [], ALM = ['DISPONIBLE', 'RESERVADA'], azar = (p: Fila) => (p.id * 37 % 101) / 101; let desde = 0, ultima = 0, nCon = 0
const conUn = (p: Fila): Fila => ({ ...p, unidad_id: SLP, solicitud_id: CIR.find(c => c.folio === p.solicitud)?.id ?? null })
function comparar(c: Fila): Fila {
  if (c.cerrado) return c.cerrado
  const t = (Date.now() - +new Date(c.iniciado_en)) / 7000, en = PZ.filter(p => ALM.includes(p.estado)), mal = PZ.filter(p => p.estado === 'EN_SALA').slice(0, 1); const leida = (p: Fila) => c.mano.includes(p.codigo) || (azar(p) < t && !c.nunca.includes(p.codigo)); const g: Record<string, Fila> = {}
  for (const p of en) { const b = g[p.bien_id] ??= { bien_id: p.bien_id, clave: p.clave, nombre: p.nombre, esperadas: 0, encontradas: 0, vigentes: 0 }; b.esperadas++; if (leida(p)) { b.encontradas++; b.vigentes++ } }
  const l = Object.values(g); return { ...c, unidad_id: SLP, antena: null, esperadas: en.length, encontradas: l.reduce((a, b) => a + b.encontradas, 0), por_bien: l, faltantes: en.filter(p => !leida(p)).map(conUn), fuera_de_lugar: t > .5 ? mal.map(conUn) : [], desconocidas: [] }
}
function rfid(s: string[], q: URLSearchParams, un: number): any {
  if (!yo().permisos.includes('almacen.ver')) throw new Falla('Tu perfil no permite esta acción', 403)
  if (s[1] === 'conteos') { if (s[2]) { const c = CON.find(x => x.id === +s[2]); if (!c) throw new Falla('Conteo no encontrado', 404); return copia(comparar(c)) } return un === SLP ? CON.map(c => ({ ...c, ...(c.cerrado ? { encontradas: c.cerrado.encontradas, esperadas: c.cerrado.esperadas } : {}), vigente: !!c.cerrado })) : [] }
  if (un !== SLP) return { antenas: [], piezas: [], desconocidas: 0 }
  const h = location.hash, ya = Date.now(); if (ya - ultima > 3000) desde = ya; ultima = ya
  const c = CIR.find(x => h === '#/cirugias/' + x.id), disp = PZ.filter(p => p.estado === 'DISPONIBLE'), extra = disp.filter((_, i) => i % 60 === 9)
  const l = c ? [...PZ.filter(p => p.solicitud === c.folio && ALM.includes(p.estado)), ...extra.slice(0, 3)] : h.includes('devoluciones') ? [...PZ.filter(p => p.estado === 'EN_DEVOLUCION'), ...extra.slice(0, 2)] : h.includes('traslados') ? extra.slice(0, 6) : disp.filter((_, i) => i % 14 === 3)
  return { antenas: [{ id: 1, nombre: 'Antena de almacén', en_linea: true, ultima_lectura: ahora() }], desconocidas: 0, piezas: Number(q.get('segundos')) < 10 ? [] : l.filter((_, i) => i * 250 <= ya - desde).map(p => ({ ...conUn(p), antena: 'Antena de almacén', leido_en: ahora() })) }
}
function rfidHacer(s: string[], d: any): any {
  if (!s[2]) { if (d.unidad_id !== SLP) throw new Falla('En la muestra el conteo se hace en el Hospital Dr. Ignacio Morones Prieto'); const disp = PZ.filter(p => p.estado === 'DISPONIBLE'); const c = { id: ++nCon, folio: `CON-2026-${String(nCon).padStart(5, '0')}`, estado: 'ABIERTO', iniciado_en: ahora(), abrio_nombre: quien(), mano: [], nunca: [disp[7]?.codigo, disp[90]?.codigo] }; CON.unshift(c); return c }
  const c = CON.find(x => x.id === +s[2])!
  if (s[3] === 'piezas') { for (const x of d.codigos) c.mano.push(pieza(x).codigo); return {} }
  if (s[3] === 'cancelar') { CON.splice(CON.indexOf(c), 1); return {} }
  const r = comparar(c); if ((r.faltantes.length || r.fuera_de_lugar.length) && !d.nota) throw new Falla('Hay diferencias. Explica qué se encontró antes de cerrar', 422)
  const f = { estado: 'CERRADO', cerrado_en: ahora(), cerro_nombre: quien(), nota: d.nota }; Object.assign(c, f, { cerrado: { ...r, ...f } }); return { folio: c.folio, incidencia: r.faltantes.length ? 'INC-2026-00002' : null }
}

function responder(u: string, met: string, d: any): any {
  const [ruta, qs] = u.split('?'), q = new URLSearchParams(qs), s = ruta.split('/').slice(1), un = Number(q.get('unidad_id')) || 0
  if (met === 'GET') {
    if (s[0] === 'cirugias') {
      if (s[1]) return copia(cir(+s[1]))
      const otras = ((grab('/cirugias?estado=TODAS&q=') ?? []) as Fila[]).filter(x => x.unidad_id !== SLP), est = q.get('estado') ?? 'ABIERTAS', t = (q.get('q') ?? '').toLowerCase(), cerr = ['CON_CEDULA', 'CANCELADA']
      return [...CIR, ...otras].filter(c => (!un || c.unidad_id === un) && (est === 'TODAS' || (est === 'ABIERTAS' ? !cerr.includes(c.estado) : c.estado === est)) && (c.folio + c.paciente + c.expediente).toLowerCase().includes(t)).sort((a, b) => Number(cerr.includes(a.estado)) - Number(cerr.includes(b.estado)))
    }
    if (s[0] === 'pacientes') { const t = (q.get('q') ?? '').toLowerCase(); return PAC.filter(p => (p.nombre_completo + p.expediente).toLowerCase().includes(t)) }
    if (s[0] === 'existencias') { const e = (grab(u) ?? grab(u, 'administrador') ?? []) as Fila[]; for (const x of e) { const pide = ({ 249: 20, 259: 15, 245: 10 } as Record<number, number>)[x.bien_id] ?? 0, tope = ({ 242: 120, 264: 90 } as Record<number, number>)[x.bien_id]; x.en_camino = un === SLP ? pide : 0; x.maximo_contrato = tope ?? null; x.contrato_pedido = 70 + pide }
      if (un === SLP) for (const x of e) { const p = PZ.filter(y => y.bien_id === x.bien_id); if (p.length) { x.disponible = p.filter(y => y.estado === 'DISPONIBLE').length; x.reservada = p.filter(y => y.estado === 'RESERVADA').length } } return e }
    if (s[0] === 'piezas') { const b = Number(q.get('bien_id')), e = q.get('estado'); return un === SLP ? PZ.filter(p => (!b || p.bien_id === b) && (!e || p.estado === e)) : [] }
    if (s[0] === 'trazabilidad') { const p = pieza(decodeURIComponent(s[1]).toUpperCase()); if (!TR[p.codigo]) { const e = p.estado, c = CIR.find(x => x.folio === p.solicitud); TR[p.codigo] = { ...p, unidad: 'Hospital Regional de Alta Especialidad Dr. Ignacio Morones Prieto', compra: 'OC-2026-00020', requisicion: 'REQ-2026-00020', proveedor: 'Proveedor Demostración, S.A. de C.V.', movimientos: [{ tipo: 'ENTRADA', referencia: 'OC-2026-00020', usuario: 'Luisa Demo', creado_en: p.entrada_en }], cirugia: c && e !== 'DISPONIBLE' ? { id: c.id, folio: c.folio, paciente: c.paciente, expediente: c.expediente } : null } } const r = copia(TR[p.codigo]); if (!yo().permisos.includes('cirugia.ver')) delete r.cirugia; return r }
    if (s[0] === 'cedulas') return [...CED, ...((grab('/cedulas') ?? []) as Fila[])].map((c): Fila => ({ ...c, estado: EST[c.id] ?? c.estado })).filter(c => !un || c.unidad_id === un)
    if (s[0] === 'documentos') return []
    if (s[0] === 'entradas') return un === SLP ? ENT : []
    if (s[0] === 'bienes' && s[2] === 'lotes') { const v: Record<string, Fila> = {}; PZ.filter(p => p.bien_id === +s[1]).forEach(p => { v[p.lote] = { id: p.id, lote: p.lote, caducidad: p.caducidad, marca: p.marca, modelo: p.modelo, registro_sanitario: p.registro_sanitario, proveedor: 'Proveedor Demostración, S.A. de C.V.' } }); return Object.values(v).sort((a, b) => b.id - a.id) }
    if (s[0] === 'tickets') return [...TK, ...((grab('/tickets') ?? []) as Fila[])].filter(t => !un || t.unidad_id === un)
    if (s[0] === 'rfid') return rfid(s, q, un)
    const directo = grab(u); if (directo) return directo
    if (s[0] === 'tablero') { const p = new URLSearchParams({ desde: '2026-01-01', hasta: '2026-12-31' }); if (un) p.set('unidad_id', String(un)); return grab('/tablero?' + p) ?? grab('/tablero?desde=2026-01-01&hasta=2026-12-31') }
    if (s[0] === 'semanal' && !s[1]) { const r = grab('/semanal'); if (un) for (const k of ['revisiones', 'incidencias']) r[k] = r[k].filter((x: Fila) => x.unidad_id === un); return r }
    if (s[0] === 'bitacora') return ((grab('/bitacora?q=') ?? []) as Fila[]).filter(b => (b.accion + b.nombre + b.folio).toLowerCase().includes((q.get('q') ?? '').toLowerCase()))
    if (s[1]) { for (const r of Object.keys(D.r)) { const g = grab(u, r); if (g) return g } return s[2] === 'mantenimientos' ? [] : (() => { throw new Falla('Este detalle no viene en la muestra', 404) })() }
    const g = grab('/' + s[0]); if (Array.isArray(g)) return un ? g.filter(x => x.unidad_id === un) : g; if (g) return g
    throw new Falla('Tu perfil no permite esta acción', 403)
  }
  if (s[0] === 'cirugias') return s[1] ? accion(+s[1], s[2], d, s[3]) : crear(d)
  if (s[0] === 'rfid') return rfidHacer(s, d)
  if (s[0] === 'entradas') {
    if (d.unidad_id !== SLP) throw new Falla('En la muestra la entrada se registra en el Hospital Dr. Ignacio Morones Prieto')
    const b = cat().bienes.find((x: Fila) => x.id === d.bien_id), ya = PZ.filter(p => p.bien_id === b.id), n0 = Math.max(ya.length ? 70 : 0, ...ya.map(p => +p.codigo.slice(-6))), folio = `ENT-2026-${String(ENT.length + 1).padStart(5, '0')}`, cod = (i: number) => `${b.clave}-${String(n0 + i).padStart(6, '0')}`
    const otro = ya.find(p => p.lote.toUpperCase() === d.lote.toUpperCase()); if (otro && otro.caducidad !== d.caducidad) throw new Falla(`El lote ${d.lote} ya está registrado con otra caducidad. Revisa el empaque`, 422)
    for (let i = 1; i <= d.cantidad; i++) {
      const p: Fila = { id: 90000 + PZ.length, codigo: cod(i), epc: Array.from(crypto.getRandomValues(new Uint8Array(12)), x => x.toString(16).padStart(2, '0')).join('').toUpperCase(), estado: 'DISPONIBLE', bien_id: b.id, clave: b.clave, nombre: b.nombre, lote: d.lote, caducidad: d.caducidad, marca: d.marca, modelo: d.modelo, registro_sanitario: d.registro_sanitario, entrada_en: ahora(), solicitud: null }
      PZ.push(p); TR[p.codigo] = { ...p, unidad: 'Hospital Regional de Alta Especialidad Dr. Ignacio Morones Prieto', compra: folio, documento: d.documento, requisicion: null, proveedor: d.proveedor, movimientos: [{ tipo: 'ENTRADA', referencia: folio, usuario: quien(), creado_en: ahora() }], cirugia: null }
    }
    const e = { id: 7000 + ENT.length, folio, piezas: d.cantidad, primero: cod(1), ultimo: cod(d.cantidad), recibido_en: ahora(), recibio: quien(), nombre: b.nombre, clave: b.clave, lote: d.lote, caducidad: d.caducidad, proveedor: d.proveedor, documento: d.documento }; ENT.unshift(e); return e
  }
  if (s[0] === 'tickets' && !s[1]) {
    const e = d.equipo_id && ((grab('/equipos') ?? []) as Fila[]).find(x => x.id === d.equipo_id), b = d.bien_id && cat().bienes.find((x: Fila) => x.id === d.bien_id), n = 2 + TK.length
    const t = { id: 5000 + n, folio: `CAT-2026-${String(n).padStart(5, '0')}`, unidad_id: d.unidad_id, unidad: yo().unidades.find((x: Fila) => x.id === d.unidad_id).nombre, tipo: d.tipo, descripcion: d.descripcion, equipo: e?.nombre, equipo_codigo: e?.codigo, insumo: b?.nombre, insumo_clave: b?.clave, estado: 'ABIERTO', reporto_nombre: quien(), limite_en: new Date(Date.now() + 432e5).toISOString() }; TK.unshift(t); return t
  }
  if (s[0] === 'pacientes') { const p = { ...d, id: 9000 + PAC.length, nombre_completo: [d.nombre, d.apellido_paterno, d.apellido_materno].filter(Boolean).join(' '), procedimientos: 0 }; PAC.unshift(p); return p }
  if (s[0] === 'devoluciones') { const ok: string[] = [], con: string[] = []; for (const x of d.codigos) { const p = pieza(x); if (p.estado !== 'EN_DEVOLUCION') throw new Falla(`La pieza ${p.codigo} no está pendiente de devolución`); const c = CIR.find(y => y.folio === p.solicitud)!; mover(p, 'DISPONIBLE', 'DEVOLUCION_CONFIRMADA', c); ok.push(p.codigo); if (!c.piezas.some((y: Fila) => y.estado === 'EN_DEVOLUCION')) { c.estado = 'CONCILIADA'; hist(c, 'Confirmar devoluciones'); con.push(c.folio) } } return { confirmadas: ok, conciliadas: con } }
  if (s[0] === 'cedulas') { const e = s[2] === 'firmada' ? 'FIRMADA' : d.aprobar ? 'VALIDADA' : 'GENERADA'; EST[s[1]] = e; const c = CIR.find(x => x.cedula_id === +s[1]); if (c) c.cedula_estado = e; return {} }
  if (s[0] === '2fa') throw new Falla('Muestra navegable: el código de verificación se activa en el sistema instalado')
  throw new Falla('Muestra navegable: esta acción se guarda en el sistema instalado')
}

window.fetch = async (r, o) => {
  let est = 200, x: any
  try { const u = String(r).replace(/^\/api/, ''); x = responder(u, o?.method ?? 'GET', typeof o?.body === 'string' ? JSON.parse(o.body) : {}) } catch (e) { est = e instanceof Falla ? e.codigo : 500; x = { error: (e as Error).message } }
  return new Response(JSON.stringify(x), { status: est === 401 ? 409 : est, headers: { 'Content-Type': 'application/json' } })
}

/* Barra para cambiar de perfil y ejemplos de PDF */
const barra = document.createElement('div'); barra.className = 'muestra'
barra.innerHTML = `<label>Ver como <select id="perfil">${ROLES.map(([k, t]) => `<option value="${k}">${t}</option>`).join('')}</select></label><span>Muestra navegable con datos ficticios. Lo que hagas se borra al recargar.</span>`
document.body.prepend(barra)
const sel = barra.querySelector('select')!
const cambiar = (r: string) => { rol = r; sel.value = r; const pm = yo().permisos as string[]; if (!(location.hash.startsWith('#/cirugias') && pm.includes('cirugia.ver'))) location.hash = '/inicio'; dispatchEvent(new Event('sga:recargar')) }
sel.onchange = () => cambiar(sel.value)
document.addEventListener('click', e => {
  const t = e.target as Element
  if (t.closest('[aria-label="Cerrar sesión"]')) { e.stopPropagation(); e.preventDefault(); sel.focus(); return }
  const a = t.closest<HTMLAnchorElement>('a[href^="/api/"]'); if (!a) return
  e.preventDefault(); const h = a.getAttribute('href')!, k = h.includes('cedula.pdf') ? 'cedula' : h.includes('solicitud.pdf') ? 'solicitud' : h.includes('reporte.') ? 'reporte' : h.includes('.zpl') ? 'rfid' : h.includes('equipos') ? 'equipo' : 'etiqueta'
  const d = document.createElement('dialog'); d.innerHTML = `<h2>${{ cedula: 'Cédula de validación', solicitud: 'Solicitud de cirugía', reporte: 'Reporte de productividad', equipo: 'Etiqueta de equipo', etiqueta: 'Etiqueta de insumo', rfid: 'Etiqueta de impresora RFID' }[k]}</h2><p style="margin-bottom:14px">Ejemplo del documento que genera el sistema instalado${h.includes('xlsx') ? '. La versión en Excel trae 11 hojas con el detalle' : k === 'rfid' ? '. Al imprimirla, la impresora también graba el número EPC en el chip' : ''}.</p><img alt="Ejemplo del documento" src="${window.SGA_IMG[k]}" style="width:100%;border:1px solid #cfd1d4;border-radius:8px"><div class="acciones"><button class="btn p">Cerrar</button></div>`
  d.querySelector('button')!.onclick = () => d.close(); d.onclose = () => d.remove(); document.body.append(d); d.showModal()
}, true)
