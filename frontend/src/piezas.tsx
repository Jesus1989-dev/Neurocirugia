import jsQR from 'jsqr'
import { createContext, useContext, useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { api, fechaHora, useDatos, type Catalogos, type Fila, type Unidad, type Yo } from './api'

/* ── Contexto ── */
export type Ctx = { yo: Yo; cat: Catalogos; recargarCat: () => void; unidad: Unidad | null; avisar: (m: string, mal?: boolean) => void; puede: (p: string) => boolean }
export const Contexto = createContext<Ctx>(null!)
export const useSga = () => useContext(Contexto)
export const ir = (r: string) => { location.hash = r }

/** Ejecuta una acción de la API con estado de espera y aviso de resultado. */
export function useAccion() {
  const { avisar } = useSga(); const [ocupado, set] = useState(false)
  const hacer = async <T,>(f: () => Promise<T>, exito?: string | ((r: T) => string)): Promise<T | undefined> => {
    set(true)
    try { const r = await f(); if (exito) avisar(typeof exito === 'string' ? exito : exito(r)); return r } catch (e) { avisar((e as Error).message, true) } finally { set(false) }
  }
  return { ocupado, hacer }
}

/* ── Iconos (familia de MAYA) ── */
const P = <circle r="1.9" fill="currentColor" stroke="none" />
const T: Record<string, ReactNode> = {
  inicio: <><path d="M4.5 11 12 5l7.5 6v8a1 1 0 0 1-1 1H14v-5.5h-4V20H5.5a1 1 0 0 1-1-1z" /><g transform="translate(12 5)">{P}</g></>,
  buscar: <><circle cx="10.5" cy="10.5" r="6" /><path d="m15 15 4 4" /><g transform="translate(19.2 19.2)">{P}</g></>,
  persona: <><circle cx="12" cy="8.5" r="3.6" /><path d="M5 20c.6-3.4 3.4-5.6 7-5.6s6.4 2.2 7 5.6" /></>,
  listo: <><circle cx="12" cy="12" r="8.2" /><path d="m8.3 12.3 2.5 2.5 4.9-5" /></>,
  mover: <><path d="M6 6h6a3 3 0 0 1 3 3v6a3 3 0 0 0 3 3" /><g transform="translate(6 6)">{P}</g><g transform="translate(18 18)">{P}</g></>,
  reloj: <><circle cx="12" cy="12" r="8.2" /><path d="M12 7.6V12l2.8 1.9" /><g transform="translate(14.8 13.9)">{P}</g></>,
  aviso: <><path d="M10.3 4.8 3.4 17a2 2 0 0 0 1.7 3h13.8a2 2 0 0 0 1.7-3L13.7 4.8a2 2 0 0 0-3.4 0z" /><path d="M12 9.5v3.6" /><g transform="translate(12 16.6) scale(.7)">{P}</g></>,
  almacen: <><ellipse cx="12" cy="6.5" rx="7" ry="2.5" /><path d="M5 6.5v11c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5v-11M5 12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5" /><g transform="translate(19 17.5)">{P}</g></>,
  tabla: <><rect x="4" y="4" width="16" height="16" rx="3" /><path d="M4 9.5h16M9.5 9.5V20" /><g transform="translate(14.8 14.8)">{P}</g></>,
  enviar: <><path d="M20 4 4 10.6l6.6 2.8L13.4 20z" /><path d="M10.6 13.4 20 4" /><g transform="translate(20 4)">{P}</g></>,
  libro: <><path d="M4 5.5h6a2 2 0 0 1 2 2v12a2 2 0 0 0-2-2H4zM20 5.5h-6a2 2 0 0 0-2 2v12a2 2 0 0 1 2-2h6z" /><g transform="translate(12 19.5)">{P}</g></>,
  equipo: <><path d="M4 7h9M17 7h3M4 17h3M11 17h9" /><g transform="translate(15 7)">{P}</g><g transform="translate(9 17)">{P}</g></>,
  capas: <><path d="m12 4 8 4-8 4-8-4zM4 12l8 4 8-4M4 16l8 4 8-4" /><g transform="translate(12 4)">{P}</g></>,
  mensaje: <><path d="M5.2 5h13.6A1.7 1.7 0 0 1 20.5 6.7v8.6a1.7 1.7 0 0 1-1.7 1.7H11l-4.5 3.5V17H5.2a1.7 1.7 0 0 1-1.7-1.7V6.7A1.7 1.7 0 0 1 5.2 5z" /><path d="M8.5 11h7" /><g transform="translate(8.5 11)">{P}</g></>,
  regreso: <><path d="M18.5 12H6M10.5 7.5 6 12l4.5 4.5" /><g transform="translate(18.5 12)">{P}</g></>,
  escudo: <><path d="M12 3.5 5.5 6v5.3c0 4.1 2.7 7.6 6.5 9.2 3.8-1.6 6.5-5.1 6.5-9.2V6z" /><g transform="translate(12 12)">{P}</g></>,
  quirofano: <><path d="M8 5.5v13L18.5 12z" /><g transform="translate(18.5 12)">{P}</g></>,
  antena: <><path d="M12 13v7M9 20h6M8.4 13.2a5 5 0 1 1 7.2 0M5.6 16a9 9 0 1 1 12.8 0" /><g transform="translate(12 9.7)">{P}</g></>,
  salir: <path d="M10 5H6a1 1 0 0 0-1 1v12a1 1 0 0 0 1 1h4M14 8l4 4-4 4M18 12H10" />, menu: <path d="M4 7h16M4 12h16M4 17h16" />, mas: <path d="M12 5v14M5 12h14" />, bajar: <path d="M12 4v11M7.5 11 12 15.5 16.5 11M5 20h14" />,
}
export const Icono = ({ n, t = 18 }: { n: string; t?: number }) => <svg width={t} height={t} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden>{T[n]}</svg>

/* ── Estados ── */
const E: Record<string, [string, string]> = {
  SIN_STOCK: ['mal', 'Sin existencias'], POR_ACUSAR: ['aviso', 'Por acusar'], PROGRAMADA: ['info', 'Programada'], EN_CIRUGIA: ['info', 'En cirugía'], POR_CONCILIAR: ['aviso', 'Por conciliar'], POR_DEVOLVER: ['aviso', 'Por confirmar devolución'], CONCILIADA: ['ok', 'Conciliada'], CON_CEDULA: ['ok', 'Con cédula'], CANCELADA: ['', 'Cancelada'],
  ENVIADA: ['aviso', 'Por autorizar'], AUTORIZADA: ['info', 'Autorizada'], RECHAZADA: ['mal', 'Rechazada'], COMPRADA: ['info', 'Por recibir'], RECIBIDA: ['ok', 'En almacén'], GENERADA: ['aviso', 'Por firmar'], FIRMADA: ['info', 'Por validar'], VALIDADA: ['ok', 'Validada'], EN_CORTE: ['ok', 'En corte mensual'],
  DISPONIBLE: ['ok', 'Disponible'], RESERVADA: ['info', 'Apartada'], EN_SALA: ['info', 'En sala'], CONSUMIDA: ['', 'Usada'], CONTAMINADA: ['mal', 'Contaminada'], EN_DEVOLUCION: ['aviso', 'Por confirmar'], EN_TRASLADO: ['aviso', 'En traslado'], RECIBIDO: ['ok', 'Recibido'], BAJA: ['', 'Baja'],
  POR_INSTALAR: ['aviso', 'Por instalar'], OPERATIVO: ['ok', 'Operativo'], EN_MANTENIMIENTO: ['aviso', 'En mantenimiento'], FUERA_DE_SERVICIO: ['mal', 'Fuera de servicio'], RETIRADO: ['', 'Retirado'], ABIERTO: ['mal', 'Abierto'], EN_ATENCION: ['aviso', 'En atención'], CERRADO: ['ok', 'Cerrado'], SOLICITADA: ['aviso', 'Por asignar'], ASIGNADA: ['ok', 'Asignada'], POR_VALIDAR: ['aviso', 'Por validar'], PROGRAMADO: ['info', 'Programado'], REALIZADO: ['ok', 'Realizado'], URGENCIA: ['mal', 'Urgencia'],
}
export const nombreEstado = (e: string) => E[e]?.[1] ?? e
export const Estado = ({ e, n }: { e: string; n?: number }) => <span className={'chip ' + (E[e]?.[0] ?? '')}>{n != null && n + ' · '}{nombreEstado(e)}</span>
export const Chip = ({ c = '', children }: { c?: string; children: ReactNode }) => <span className={'chip ' + c}>{children}</span>
export const Nota = ({ c = '', titulo, children }: { c?: string; titulo?: string; children?: ReactNode }) => <div className={'nota ' + c} role={c === 'mal' ? 'alert' : undefined}><Icono n={c ? 'aviso' : 'listo'} /><div>{titulo && <b>{titulo}</b>}{children}</div></div>

/* ── Estructura ── */
export const Cabeza = ({ ante, titulo, children, acciones }: { ante: string; titulo: string; children?: ReactNode; acciones?: ReactNode }) =>
  <header className="cabeza"><div><div className="ante">{ante}</div><h1>{titulo}</h1>{children && <p className="intro">{children}</p>}</div>{acciones && <div className="fila">{acciones}</div>}</header>
export const Carga = ({ d, children }: { d: { datos?: any; error?: string }; children: ReactNode }) => d.error ? <Nota c="mal" titulo="No se pudo cargar">{d.error}</Nota> : d.datos === undefined ? <p className="vacio" role="status">Cargando…</p> : <>{children}</>
export const Campo = ({ t, ayuda, todo, children }: { t: string; ayuda?: string; todo?: boolean; children: ReactNode }) => <label className={'campo' + (todo ? ' todo' : '')}><span>{t}</span>{children}{ayuda && <small>{ayuda}</small>}</label>
export const Seg = <V extends string>({ v, set, op, nombre }: { v: V | undefined; set: (v: V) => void; op: [V, string][]; nombre: string }) => <div className="seg" role="group" aria-label={nombre}>{op.map(([k, t]) => <button type="button" key={k} aria-pressed={v === k} onClick={() => set(k)}>{t}</button>)}</div>
export const Tabs = <V extends string>({ v, set, op }: { v: V; set: (v: V) => void; op: [V, string][] }) => <div className="tabs" role="tablist">{op.map(([k, t]) => <button type="button" role="tab" key={k} aria-selected={v === k} onClick={() => set(k)}>{t}</button>)}</div>

export type Col = { t: string; v: (f: Fila) => ReactNode; num?: boolean }
export const Tabla = ({ cols, filas, vacio, abrir, clave = f => f.id }: { cols: Col[]; filas: Fila[]; vacio: string; abrir?: (f: Fila) => void; clave?: (f: Fila) => string | number }) =>
  !filas.length ? <p className="vacio">{vacio}</p> : <div className="desliza"><table className="tarjetas"><thead><tr>{cols.map(c => <th key={c.t} className={c.num ? 'num' : ''}>{c.t}</th>)}</tr></thead>
    <tbody>{filas.map(f => <tr key={clave(f)} className={abrir ? 'ir' : ''} tabIndex={abrir ? 0 : undefined} onClick={abrir && (() => abrir(f))} onKeyDown={abrir && (e => e.key === 'Enter' && e.target === e.currentTarget && abrir(f))}>{cols.map(c => <td key={c.t} data-t={c.t} className={c.num ? 'num' : ''}><div>{c.v(f)}</div></td>)}</tr>)}</tbody></table></div>

export function Dialogo({ titulo, cerrar, children, ancho }: { titulo: string; cerrar: () => void; children: ReactNode; ancho?: boolean }) {
  const r = useRef<HTMLDialogElement>(null); const id = useId()
  useEffect(() => { r.current?.showModal() }, [])
  return <dialog ref={r} className={ancho ? 'ancho' : ''} aria-labelledby={id} onCancel={e => { e.preventDefault(); cerrar() }}><h2 id={id}>{titulo}</h2>{children}</dialog>
}

/** Diálogo que pide un solo texto (motivo, solución…). */
export function PedirTexto({ titulo, etiqueta, boton, cerrar, enviar, rojo }: { titulo: string; etiqueta: string; boton: string; cerrar: () => void; enviar: (t: string) => Promise<unknown>; rojo?: boolean }) {
  const [t, set] = useState(''); const { ocupado, hacer } = useAccion()
  return <Dialogo titulo={titulo} cerrar={cerrar}><form onSubmit={(e: FormEvent) => { e.preventDefault(); hacer(async () => { await enviar(t); cerrar() }) }}>
    <Campo t={etiqueta}><textarea required autoFocus value={t} onChange={e => set(e.target.value)} /></Campo>
    <div className="acciones"><button type="button" className="btn" onClick={cerrar}>Volver</button><button className={'btn ' + (rojo ? 'r' : 'p')} disabled={ocupado}>{boton}</button></div></form></Dialogo>
}

/** Busca un QR en una foto; prueba varios tamaños porque las cámaras entregan imágenes muy grandes. */
async function qrDeFoto(f: File): Promise<string | null> {
  const im = await createImageBitmap(f); const l = document.createElement('canvas'), x = l.getContext('2d', { willReadFrequently: true })!
  for (const lado of [1000, 1600, 600, 2400]) {
    const k = Math.min(1, lado / Math.max(im.width, im.height)); l.width = im.width * k; l.height = im.height * k; x.drawImage(im, 0, 0, l.width, l.height)
    const q = jsQR(x.getImageData(0, 0, l.width, l.height).data, l.width, l.height); if (q?.data) return q.data
  }
  return null
}

/* ── Lectura por antena: la persona revisa antes de registrar ── */
/** Dice si una pieza leída corresponde a lo que se está haciendo: 'si' se marca sola, 'puede' se elige a mano, 'no' solo se informa. */
export type Regla = (p: Fila) => ['si' | 'puede' | 'no', string?]
export function useSondeo(recargar: () => void, ms = 1500) { useEffect(() => { const t = setInterval(() => { if (!document.hidden) recargar() }, ms); return () => clearInterval(t) }, [recargar, ms]) }
export const Antenas = ({ l }: { l: Fila[] }) => !l.length ? <Nota c="aviso" titulo="Esta unidad no tiene antenas registradas">El administrador las da de alta en Usuarios y perfiles, Lectores RFID.</Nota> : <div className="fila">{l.map(a => <Chip key={a.id} c={a.en_linea ? 'ok' : 'mal'}>{a.nombre}: {a.en_linea ? 'en línea' : a.ultima_lectura ? 'sin señal desde ' + fechaHora(a.ultima_lectura) : 'nunca se ha conectado'}</Chip>)}</div>
function LeerAntena({ unidadId, regla, esperadas, cerrar, confirmar }: { unidadId: number; regla: Regla; esperadas?: Fila[]; cerrar: () => void; confirmar: (c: string[]) => unknown }) {
  const d = useDatos<Fila>(`/rfid/vivo?unidad_id=${unidadId}&segundos=30`); useSondeo(d.recargar); const { ocupado, hacer } = useAccion()
  const [vis, setVis] = useState<Record<string, Fila>>({}); const [man, setMan] = useState<Record<string, boolean>>({})
  useEffect(() => { if (d.datos) setVis(v => ({ ...v, ...Object.fromEntries(d.datos!.piezas.map((p: Fila) => [p.codigo, p])) })) }, [d.datos])
  const l = Object.values(vis).map(p => { const [r, m] = p.unidad_id !== unidadId ? ['no', 'Es de ' + p.unidad] as ReturnType<Regla> : regla(p); return { ...p, r, m } as Fila }); const van = l.filter(p => p.r !== 'no'), otras = l.filter(p => p.r === 'no'); const sel = van.filter(p => man[p.codigo] ?? p.r === 'si').map(p => p.codigo as string)
  const faltan = esperadas?.filter(p => !vis[p.codigo]) ?? []
  return <Dialogo titulo="Lectura por antena" cerrar={cerrar}><div className="pila" style={{ gap: 14 }}><p>Acerca el material a la antena. Nada se registra hasta que lo confirmes.</p><Carga d={d}>{d.datos && <><Antenas l={d.datos.antenas} />
    {esperadas && <div><b>{esperadas.length - faltan.length} de {esperadas.length} piezas esperadas</b><div className="medidor"><i style={{ '--v': (esperadas.length ? (esperadas.length - faltan.length) / esperadas.length * 100 : 0) + '%' } as any} /></div>{faltan.length > 0 && faltan.length <= 4 && <p className="sub">Falta leer: {faltan.map(p => `${p.nombre} (${p.codigo})`).join(', ')}</p>}</div>}
    {van.length ? <div className="lectura">{van.map(p => <label key={p.codigo} className="marcar"><input type="checkbox" checked={sel.includes(p.codigo)} onChange={e => setMan({ ...man, [p.codigo]: e.target.checked })} /><span><b>{p.nombre}</b><small><span className="mono">{p.codigo}</span> · lote {p.lote}{p.m && ' · ' + p.m}</small></span></label>)}</div> : <p className="vacio" role="status">Leyendo…</p>}
    {otras.length > 0 && <details><summary>{otras.length} {otras.length === 1 ? 'etiqueta leída que no corresponde' : 'etiquetas leídas que no corresponden'}</summary><div className="lectura">{otras.map(p => <div key={p.codigo}><b>{p.nombre}</b><small><span className="mono">{p.codigo}</span> · {p.m ?? nombreEstado(p.estado)}</small></div>)}</div></details>}</>}</Carga></div>
    <div className="acciones"><button type="button" className="btn" onClick={cerrar}>Cancelar</button><button type="button" className="btn p" disabled={!sel.length || ocupado} onClick={() => hacer(async () => { await confirmar(sel); cerrar() })}>Registrar {sel.length || ''} {sel.length === 1 ? 'pieza' : 'piezas'}</button></div></Dialogo>
}

/* ── Escáner: lector de mano o teclado, cámara del teléfono y antena RFID ── */
export function Escaner({ unidadId, alLeer, etiqueta = 'Escanea o escribe el código', regla, esperadas }: { unidadId: number; alLeer: (codigos: string[]) => unknown; etiqueta?: string; regla?: Regla; esperadas?: Fila[] }) {
  const [ant, setAnt] = useState(false); const [txt, set] = useState(''); const [cam, setCam] = useState(false); const video = useRef<HTMLVideoElement>(null); const { avisar } = useSga(); const { ocupado, hacer } = useAccion()
  const leer = useRef(alLeer); leer.current = alLeer
  useEffect(() => {
    if (!cam) return
    let flujo: MediaStream | undefined, cuadro = 0, vivo = true; const ultimo = { c: '', t: 0 }; const lienzo = document.createElement('canvas')
    if (!navigator.mediaDevices) { avisar('La cámara solo funciona con una conexión segura (https)', true); setCam(false); return }
    navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } }).then(async s => {
      flujo = s; if (!vivo) return s.getTracks().forEach(t => t.stop())
      const v = video.current!; v.srcObject = s; await v.play().catch(() => { })
      const paso = () => {
        if (!vivo) return
        if (v.videoWidth) {
          const k = Math.min(1, 640 / v.videoWidth); lienzo.width = v.videoWidth * k; lienzo.height = v.videoHeight * k
          const x = lienzo.getContext('2d', { willReadFrequently: true })!; x.drawImage(v, 0, 0, lienzo.width, lienzo.height)
          const q = jsQR(x.getImageData(0, 0, lienzo.width, lienzo.height).data, lienzo.width, lienzo.height)
          if (q?.data && (q.data !== ultimo.c || Date.now() - ultimo.t > 2500)) { ultimo.c = q.data; ultimo.t = Date.now(); navigator.vibrate?.(60); leer.current([q.data]) }
        }
        cuadro = window.setTimeout(paso, 140)
      }; paso()
    }).catch(() => { avisar('No se pudo abrir la cámara. Revisa el permiso del navegador', true); setCam(false) })
    return () => { vivo = false; clearTimeout(cuadro); flujo?.getTracks().forEach(t => t.stop()) }
  }, [cam])
  return <div className="escaner">
    <Campo t={etiqueta}><input value={txt} onChange={e => set(e.target.value)} placeholder="SLP-I005-000001" autoComplete="off" autoCapitalize="characters" onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); if (txt.trim()) { leer.current([txt.trim().toUpperCase()]); set('') } } }} /></Campo>
    {cam && <video ref={video} playsInline muted aria-label="Vista de la cámara" />}
    <div className="fila"><button type="button" className="btn ch" onClick={() => setCam(!cam)}>{cam ? 'Cerrar cámara' : 'Usar cámara'}</button><label className={'btn ch foto' + (ocupado ? ' quieto' : '')}>Foto del QR<input type="file" accept="image/*" capture="environment" disabled={ocupado} onChange={e => { const f = e.target.files?.[0]; e.target.value = ''; if (f) hacer(async () => { const q = await qrDeFoto(f).catch(() => null); if (!q) throw new Error('No se ve un QR en la foto. Acércate y evita reflejos'); await leer.current([q]) }) }} /></label>{regla && <button type="button" className="btn ch" onClick={() => setAnt(true)}>Leer antena RFID</button>}</div>
    {ant && regla && <LeerAntena unidadId={unidadId} regla={regla} esperadas={esperadas} cerrar={() => setAnt(false)} confirmar={c => leer.current(c)} />}
  </div>
}

/* ── Buscador de catálogo ── */
export type Opcion = { id: number; nombre: string; detalle: string; lado?: ReactNode }
const plano = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
export function Buscador({ t, opciones, elegir, vacio, foco }: { t: string; opciones: Opcion[]; elegir: (o: Opcion) => void; vacio: string; foco?: boolean }) {
  const [q, setQ] = useState(''); const ps = plano(q).split(/\s+/).filter(Boolean); const l = opciones.filter(o => { const x = plano(o.nombre + ' ' + o.detalle); return ps.every(p => x.includes(p)) }); const toma = (o: Opcion) => { elegir(o); setQ('') }
  return <div className="buscador"><Campo t={t}><input type="search" autoFocus={foco} value={q} placeholder="Escribe el nombre o la clave" autoComplete="off" onChange={e => setQ(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); if (l.length === 1) toma(l[0]) } }} /></Campo>
    {l.length ? <div className="opciones">{l.map(o => <button type="button" key={o.id} onClick={() => toma(o)}><span><b>{o.nombre}</b><small>{o.detalle}</small></span>{o.lado}</button>)}</div> : <p className="vacio">{q ? 'Nada del catálogo coincide.' : vacio}</p>}</div>
}

/* ── Gráficas de una sola serie ── */
export const Barras = ({ d, formato = String, vacio = 'Sin datos en el periodo' }: { d: [string, number][]; formato?: (n: number) => string; vacio?: string }) => {
  const m = Math.max(1, ...d.map(x => x[1])); return !d.length ? <p className="vacio">{vacio}</p> : <div className="barras">{d.map(([n, v], i) => <div className="barra" key={i} title={`${n}: ${formato(v)}`}><span>{n}</span><b>{formato(v)}</b><i style={{ '--v': (v / m) * 100 + '%' } as any} /></div>)}</div>
}
export const Columnas = ({ d, formato = String }: { d: [string, number][]; formato?: (n: number) => string }) => {
  const m = Math.max(1, ...d.map(x => x[1])); return !d.length ? <p className="vacio">Sin datos en el periodo</p> : <figure><div className="columnas">{d.map(([n, v]) => <div key={n} title={`${n}: ${formato(v)}`}><span>{formato(v)}</span><i style={{ '--v': (v / m) * 82 + '%' } as any} /></div>)}</div><div className="ejes" aria-hidden>{d.map(([n]) => <span key={n}>{n}</span>)}</div></figure>
}

/* ── Expediente digital ── */
export function Documentos({ entidad, id, editar, tipoInicial, alCambiar }: { entidad: string; id: number; editar: boolean; tipoInicial: string; alCambiar?: () => void }) {
  const { cat } = useSga(); const { ocupado, hacer } = useAccion(); const [ds, set] = useState<Fila[]>(); const [tipo, setTipo] = useState(tipoInicial)
  const cargar = () => api(`/documentos/${entidad}/${id}`).then(set).catch(() => set([])); useEffect(() => { cargar() }, [entidad, id])
  const subir = (f?: File) => f && hacer(async () => { const d = new FormData(); d.set('tipo', tipo); d.set('archivo', f); await api(`/documentos/${entidad}/${id}`, 'POST', d); await cargar(); alCambiar?.() }, 'Documento guardado')
  return <div className="pila" style={{ gap: 12 }}>
    {ds?.map(d => <div key={d.id} className="fila"><Icono n="libro" /><a href={`/api/documento/${d.id}`} target="_blank" rel="noreferrer">{d.nombre}</a><span className="sub">{d.tipo_nombre} · {d.subio}</span></div>)}
    {ds && !ds.length && <p className="sub">Todavía no hay documentos.</p>}
    {editar && <div className="campos"><Campo t="Tipo de documento"><select value={tipo} onChange={e => setTipo(e.target.value)}>{cat.valores.DOCUMENTO.filter(v => v.activo).map(v => <option key={v.clave} value={v.clave}>{v.nombre}</option>)}</select></Campo><Campo t="Archivo" ayuda="PDF, PNG, JPG o XML, hasta 20 MB"><input type="file" disabled={ocupado} accept=".pdf,.png,.jpg,.jpeg,.xml" onChange={e => { subir(e.target.files?.[0]); e.target.value = '' }} /></Campo></div>}
  </div>
}
export const ElegirUnidad = () => <Nota titulo="Elige una unidad médica">Esta pantalla trabaja con una sola unidad. Selecciónala en la parte superior.</Nota>
