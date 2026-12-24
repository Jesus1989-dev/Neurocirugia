import '@fontsource-variable/albert-sans'
import '@fontsource/michroma'
import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { api, iniciales, type Catalogos, type Yo } from './api'
import './estilos.css'
import { Admin } from './paginas/Admin'
import { Almacen, Devoluciones, Requisiciones, Traslados, Trazabilidad } from './paginas/Abasto'
import { Cedulas, Cirugia, Cirugias, NuevaCirugia } from './paginas/Cirugias'
import { Equipos, MesaAyuda, Semanal, Tecnicos } from './paginas/Equipos'
import { Rfid } from './paginas/Rfid'
import { Inicio, Reportes } from './paginas/Tablero'
import { Campo, Contexto, Icono, Nota } from './piezas'
import { Activar, Inactividad, Seguridad } from './Sesion'

const Logo = () => <img src={import.meta.env.BASE_URL + 'zagapharm.png'} alt="Zagapharm" />

const CAJA = ({ children }: { children: ReactNode }) => <div className="acceso"><div className="tarjeta"><div className="logo"><Logo /><span>Gestión de<br />neurocirugía</span></div>{children}</div></div>
function Entrar({ listo, aviso }: { listo: () => void; aviso?: string }) {
  const [u, setU] = useState(''); const [c, setC] = useState(''); const [k, setK] = useState(''); const [pide, setPide] = useState(false); const [e, setE] = useState(''); const [oc, setOc] = useState(false)
  const otra = () => { setPide(false); setC(''); setK(''); setE('') }
  const enviar = async (ev: FormEvent) => { ev.preventDefault(); setOc(true); setE(''); try { const r = await api('/entrar', 'POST', { usuario: u, clave: c, codigo: pide ? k : null }); if (r.falta_codigo) setPide(true); else listo() } catch (x) { setE((x as Error).message); setK('') } finally { setOc(false) } }
  return <CAJA>{pide ? <form onSubmit={enviar}><h2>Código de verificación</h2><p className="intro">Abre la app de verificación en tu teléfono y escribe el código que aparece.</p><div className="pila" style={{ gap: 14 }}>{e && <Nota c="mal">{e}</Nota>}<Campo t="Código" ayuda="¿Sin tu teléfono? Usa un código de respaldo"><input required autoFocus autoComplete="one-time-code" autoCapitalize="none" maxLength={14} value={k} onChange={x => setK(x.target.value)} /></Campo><button className="btn p" style={{ minHeight: 48 }} disabled={oc}>Entrar</button><button type="button" className="btn t" onClick={otra}>Usar otra cuenta</button></div></form>
    : <form onSubmit={enviar}><h2>Inicia sesión</h2><p className="intro">Usa la cuenta que te asignó el administrador del sistema.</p><div className="pila" style={{ gap: 14 }}>{e ? <Nota c="mal">{e}</Nota> : aviso && <Nota c="aviso">{aviso}</Nota>}<Campo t="Usuario"><input required autoFocus autoComplete="username" autoCapitalize="none" value={u} onChange={x => setU(x.target.value)} /></Campo><Campo t="Contraseña"><input required type="password" autoComplete="current-password" value={c} onChange={x => setC(x.target.value)} /></Campo>
      <button className="btn p" style={{ minHeight: 48 }} disabled={oc}>Entrar</button><p className="sub" style={{ textAlign: 'center' }}>La cuenta se bloquea después de 5 intentos fallidos.</p></div></form>}</CAJA>
}

function CambiarClave({ listo }: { listo: () => void }) {
  const [a, setA] = useState(''); const [n, setN] = useState(''); const [r, setR] = useState(''); const [e, setE] = useState('')
  const enviar = async (ev: FormEvent) => { ev.preventDefault(); if (n !== r) return setE('Las contraseñas nuevas no coinciden'); try { await api('/clave', 'POST', { actual: a, nueva: n }); listo() } catch (x) { setE((x as Error).message) } }
  return <div className="acceso"><form className="tarjeta pila" style={{ gap: 14 }} onSubmit={enviar}><div className="logo" style={{ marginBottom: 6 }}><Logo /><span>Gestión de<br />neurocirugía</span></div><h2 style={{ margin: 0 }}>Crea tu contraseña</h2><p>Tu contraseña actual es temporal. Elige una de al menos 10 caracteres, con letras y números.</p>{e && <Nota c="mal">{e}</Nota>}
    <Campo t="Contraseña temporal"><input required type="password" autoComplete="current-password" value={a} onChange={x => setA(x.target.value)} /></Campo><Campo t="Contraseña nueva"><input required type="password" autoComplete="new-password" minLength={10} value={n} onChange={x => setN(x.target.value)} /></Campo><Campo t="Repite la contraseña nueva"><input required type="password" autoComplete="new-password" value={r} onChange={x => setR(x.target.value)} /></Campo><button className="btn p">Guardar y continuar</button></form></div>
}

/** ruta, título, icono, permisos que la muestran (basta uno) */
const MENU: [string, string, string, string[]][] = [
  ['/inicio', 'Inicio', 'inicio', []],
  ['/cirugias', 'Cirugías', 'quirofano', ['cirugia.ver']],
  ['/cedulas', 'Cédulas de validación', 'listo', ['cedula.ver']],
  ['/requisiciones', 'Requisiciones y compras', 'enviar', ['requisicion.ver']],
  ['/almacen', 'Almacén', 'almacen', ['almacen.ver']],
  ['/devoluciones', 'Devoluciones de sala', 'regreso', ['almacen.devolucion']],
  ['/traslados', 'Traslados', 'mover', ['almacen.trasladar', 'almacen.recibir', 'cirugia.surtir']],
  ['/trazabilidad', 'Trazabilidad', 'buscar', ['almacen.ver']],
  ['/rfid', 'Lectura RFID', 'antena', ['almacen.ver']],
  ['/semanal', 'Revisión semanal', 'tabla', ['inventario.revisar', 'inventario.validar', 'incidencia.registrar']],
  ['/equipos', 'Equipo médico', 'equipo', ['equipo.ver']],
  ['/mesa-ayuda', 'Mesa de ayuda', 'mensaje', ['ticket.crear', 'ticket.atender']],
  ['/tecnicos', 'Personal técnico', 'reloj', ['tecnico.solicitar', 'tecnico.asignar', 'cirugia.acusar']],
  ['/reportes', 'Tablero y reportes', 'capas', ['tablero.ver']],
  ['/usuarios', 'Usuarios y perfiles', 'persona', ['usuario.gestionar']],
  ['/catalogos', 'Catálogos y contratos', 'libro', ['catalogo.editar']],
  ['/bitacora', 'Bitácora', 'escudo', ['bitacora.ver']],
]
const useRuta = () => { const [r, set] = useState(location.hash.slice(1) || '/inicio'); useEffect(() => { const f = () => { set(location.hash.slice(1) || '/inicio'); scrollTo(0, 0) }; addEventListener('hashchange', f); return () => removeEventListener('hashchange', f) }, []); return r }

function App({ yo, salir, cambio }: { yo: Yo; salir: (porInactividad?: boolean) => void; cambio: () => void }) {
  const [seg, setSeg] = useState(false)
  const ruta = useRuta(); const [cat, setCat] = useState<Catalogos>(); const [menu, setMenu] = useState(false); const [err, setErr] = useState('')
  const [uid, setUid] = useState<number | null>(yo.unidades.length === 1 ? yo.unidades[0].id : null); const [av, setAv] = useState<{ m: string; mal?: boolean; k: number }>()
  const cargar = useCallback(() => { api<Catalogos>('/catalogos').then(setCat).catch(e => setErr(e.message)) }, []); useEffect(cargar, [cargar]); useEffect(() => setMenu(false), [ruta])
  const avisar = useCallback((m: string, mal?: boolean) => setAv({ m, mal, k: Date.now() }), []); useEffect(() => { if (av) { const t = setTimeout(() => setAv(undefined), av.mal ? 7000 : 3500); return () => clearTimeout(t) } }, [av])
  const puede = useCallback((p: string) => yo.permisos.includes(p), [yo]); const unidad = yo.unidades.find(u => u.id === uid) ?? null
  const ctx = useMemo(() => ({ yo, cat: cat!, recargarCat: cargar, unidad, avisar, puede }), [yo, cat, cargar, unidad, avisar, puede])
  const visibles = MENU.filter(m => !m[3].length || m[3].some(puede)); const base = '/' + ruta.split('/')[1]; const act = visibles.find(m => m[0] === base); const arg = ruta.split('/')[2]
  let pag: ReactNode
  if (err) pag = <Nota c="mal" titulo="No se pudieron cargar los catálogos">{err}</Nota>
  else if (!cat) pag = <p className="vacio" role="status">Cargando…</p>
  else if (!act) pag = <Nota c="aviso" titulo="Esta pantalla no está disponible">Tu perfil no tiene acceso a ella.</Nota>
  else pag = ({ '/inicio': <Inicio />, '/cirugias': arg === 'nueva' ? <NuevaCirugia /> : arg ? <Cirugia id={+arg} key={arg} /> : <Cirugias />, '/cedulas': <Cedulas />, '/requisiciones': <Requisiciones id={arg} />, '/almacen': <Almacen />, '/devoluciones': <Devoluciones />, '/traslados': <Traslados />, '/trazabilidad': <Trazabilidad codigo={arg} />, '/rfid': <Rfid />, '/semanal': <Semanal />, '/equipos': <Equipos id={arg} />, '/mesa-ayuda': <MesaAyuda />, '/tecnicos': <Tecnicos />, '/reportes': <Reportes />, '/usuarios': <Admin seccion="usuarios" />, '/catalogos': <Admin seccion="catalogos" />, '/bitacora': <Admin seccion="bitacora" /> } as Record<string, ReactNode>)[base]
  const partidas = [...new Set(yo.unidades.map(u => u.partida))]
  return <Contexto value={ctx}><div className="app">
    <div className={'velo' + (menu ? ' abierto' : '')} onClick={() => setMenu(false)} />
    <aside className={'lado' + (menu ? ' abierto' : '')} id="menu"><div className="marca"><Logo /><div><b>Neurocirugía</b><span>{yo.organizacion === 'ORGANISMO' ? 'Acceso del organismo' : 'Zagapharm'}</span></div></div><div className="rol">{yo.perfil_nombre}</div>
      <nav className="nav" aria-label="Principal">{visibles.map(([r, t, i]) => <a key={r} href={'#' + r} aria-current={base === r ? 'page' : undefined}><Icono n={i} />{t}</a>)}</nav>
      <div className="yo"><div className="av">{iniciales(yo.nombre)}</div><div><b>{yo.nombre}</b><span>{yo.usuario}</span></div><button aria-label="Seguridad de la cuenta" title="Seguridad de la cuenta" onClick={() => setSeg(true)}><Icono n="escudo" /></button><button aria-label="Cerrar sesión" title="Cerrar sesión" onClick={() => salir()}><Icono n="salir" /></button></div></aside>
    <div className="cuerpo"><div className="arriba"><button className="solo-movil btn ch" aria-label="Abrir menú" aria-expanded={menu} aria-controls="menu" onClick={() => setMenu(!menu)}><Icono n="menu" /></button><div className="miga"><span>Neurocirugía › </span><b>{act?.[1] ?? 'Sin acceso'}</b></div><div className="sep" />
      {yo.unidades.length === 1 ? <span className="pildora unidad">{yo.unidades[0].nombre}</span> : <select className="pildora unidad" aria-label="Unidad médica" value={uid ?? ''} onChange={e => setUid(e.target.value ? +e.target.value : null)}><option value="">Todas las unidades ({yo.unidades.length})</option>{partidas.map(p => <optgroup key={p} label={p}>{yo.unidades.filter(u => u.partida === p).map(u => <option key={u.id} value={u.id}>{u.nombre}</option>)}</optgroup>)}</select>}</div>
      <main>{pag}</main></div></div>
    {seg && <Seguridad yo={yo} cerrar={() => setSeg(false)} cambio={cambio} />}{!!yo.minutos_inactividad && <Inactividad minutos={yo.minutos_inactividad} salir={() => salir(true)} />}
    {av && <div key={av.k} className={'brindis' + (av.mal ? ' mal' : '')} role={av.mal ? 'alert' : 'status'} popover="manual" ref={e => { e?.showPopover?.() }} style={{ inset: 'auto', left: '50%', bottom: 24, border: 0 }}>{av.m}</div>}</Contexto>
}

function Raiz() {
  const [yo, set] = useState<Yo | null>(); const [aviso, setAviso] = useState(''); const cargar = useCallback(() => { api<Yo>('/yo').then(y => { setAviso(''); set(y) }).catch(() => set(null)) }, [])
  useEffect(() => { cargar(); const f = () => set(y => { if (y) setAviso('Tu sesión terminó. Vuelve a entrar.'); return null }); addEventListener('sga:salir', f); addEventListener('sga:recargar', cargar); return () => { removeEventListener('sga:salir', f); removeEventListener('sga:recargar', cargar) } }, [cargar])
  if (yo === undefined) return null
  if (!yo) return <Entrar listo={cargar} aviso={aviso} />
  const salir = (inactivo?: boolean) => { api('/salir', 'POST').catch(() => { }).finally(() => { if (!inactivo) location.hash = ''; setAviso(inactivo ? 'Cerramos tu sesión porque nadie usó el equipo.' : ''); set(null) }) }
  if (yo.debe_cambiar_clave) return <CambiarClave listo={cargar} />
  if (yo.exige_2fa && !yo.totp_activo) return <CAJA><h2>Protege tu cuenta</h2><p className="intro">Tu perfil necesita un código de verificación además de la contraseña.</p><Activar listo={cargar} volver={<button type="button" className="btn" onClick={() => salir()}>Salir</button>} /></CAJA>
  return <App key={yo.usuario} yo={yo} salir={salir} cambio={cargar} />
}
createRoot(document.getElementById('raiz')!).render(<Raiz />)
