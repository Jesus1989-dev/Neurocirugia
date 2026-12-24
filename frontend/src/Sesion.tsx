import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { api, marcarActividad, ultimaActividad, type Yo } from './api'
import { Campo, Dialogo, Nota } from './piezas'

/** Avisa un minuto antes y cierra la sesión si nadie usa el equipo. El servidor aplica el mismo límite por su cuenta. */
export function Inactividad({ minutos, salir }: { minutos: number; salir: () => void }) {
  const [faltan, setFaltan] = useState<number | null>(null); const fin = useRef(salir); fin.current = salir; const aviso = useRef(false); const latido = useRef(Date.now())
  const seguir = () => { aviso.current = false; setFaltan(null); marcarActividad(); api('/actividad', 'POST').catch(() => { }) }
  useEffect(() => {
    marcarActividad()
    const toca = () => { if (!aviso.current) marcarActividad() }        // con el aviso abierto hay que elegir, no basta con mover el ratón
    const ev = ['pointerdown', 'pointermove', 'keydown', 'wheel', 'touchstart'] as const; ev.forEach(e => addEventListener(e, toca, { passive: true }))
    const t = setInterval(() => {
      const quieto = (Date.now() - ultimaActividad()) / 1000, resta = Math.ceil(minutos * 60 - quieto)
      if (resta <= 0) { clearInterval(t); fin.current(); return }
      aviso.current = resta <= 60; setFaltan(resta <= 60 ? resta : null)
      if (quieto < 60 && Date.now() - latido.current > 60000) { latido.current = Date.now(); api('/actividad', 'POST').catch(() => { }) }   // quien llena un formulario largo sigue activo
    }, 1000)
    return () => { clearInterval(t); ev.forEach(e => removeEventListener(e, toca)) }
  }, [minutos])
  return faltan == null ? null : <Dialogo titulo="¿Sigues ahí?" cerrar={seguir}><p role="alert">Por seguridad, tu sesión se cierra en <b>{faltan} {faltan === 1 ? 'segundo' : 'segundos'}</b>. Lo que no hayas guardado se pierde.</p><div className="acciones"><button className="btn" onClick={salir}>Cerrar sesión</button><button className="btn p" autoFocus onClick={seguir}>Seguir trabajando</button></div></Dialogo>
}

/** Alta del código de verificación: escanear, confirmar y guardar los códigos de respaldo. */
export function Activar({ listo, volver }: { listo: () => void; volver?: ReactNode }) {
  const [d, setD] = useState<{ qr: string; secreto: string }>(); const [c, setC] = useState(''); const [r, setR] = useState<string[]>(); const [e, setE] = useState(''); const [oc, setOc] = useState(false); const [ok, setOk] = useState(false)
  useEffect(() => { let vivo = true; api('/2fa/iniciar', 'POST').then(x => vivo && setD(x)).catch(x => vivo && setE(x.message)); return () => { vivo = false } }, [])
  const enviar = async (ev: FormEvent) => { ev.preventDefault(); setOc(true); setE(''); try { setR((await api('/2fa/activar', 'POST', { codigo: c })).respaldo) } catch (x) { setE((x as Error).message); setC('') } finally { setOc(false) } }
  if (r) return <div className="pila" style={{ gap: 14 }}><Nota titulo="Código de verificación activo">Desde ahora lo pediremos al entrar.</Nota><p><b>Guarda estos códigos de respaldo.</b> Sirven si pierdes el teléfono. Cada uno funciona una sola vez y no se vuelven a mostrar.</p><div className="respaldo mono">{r.map(x => <span key={x}>{x}</span>)}</div><label className="marcar"><input type="checkbox" checked={ok} onChange={x => setOk(x.target.checked)} />Ya los guardé en un lugar seguro</label><div className="acciones" style={{ margin: 0 }}><button type="button" className="btn" onClick={() => print()}>Imprimir</button><button type="button" className="btn p" disabled={!ok} onClick={listo}>Continuar</button></div></div>
  return <form className="pila" style={{ gap: 14 }} onSubmit={enviar}>{e && <Nota c="mal">{e}</Nota>}<ol className="lista-pasos"><li>Instala en tu teléfono Google Authenticator, Microsoft Authenticator u otra app similar.</li><li>En la app agrega una cuenta y escanea este código.</li><li>Escribe aquí los 6 números que aparecen.</li></ol>
    {d && <><img className="qr2fa" src={d.qr} alt="Código QR para la app de verificación" /><details><summary>No puedo escanear</summary><p className="sub" style={{ marginTop: 6 }}>Captura esta clave en la app: <span className="mono" style={{ userSelect: 'all' }}>{d.secreto}</span></p></details></>}
    <Campo t="Código de 6 números"><input required inputMode="numeric" autoComplete="one-time-code" pattern="[0-9 ]{6,7}" maxLength={7} value={c} onChange={x => setC(x.target.value)} /></Campo><div className="acciones" style={{ margin: 0 }}>{volver}<button className="btn p" disabled={oc || !d}>Activar</button></div></form>
}

/** Seguridad de la cuenta: activar el código o quitarlo para cambiar de teléfono. */
export function Seguridad({ yo, cerrar, cambio }: { yo: Yo; cerrar: () => void; cambio: () => void }) {
  const [paso, setPaso] = useState<'ver' | 'activar' | 'quitar'>('ver'); const [k, setK] = useState(''); const [c, setC] = useState(''); const [e, setE] = useState(''); const [oc, setOc] = useState(false)
  const quitar = async (ev: FormEvent) => { ev.preventDefault(); setOc(true); setE(''); try { await api('/2fa/quitar', 'POST', { clave: k, codigo: c }); setPaso('activar') } catch (x) { setE((x as Error).message) } finally { setOc(false) } }
  const fin = () => { cambio(); cerrar() }; const no = <button type="button" className="btn" onClick={fin}>Cerrar</button>
  return <Dialogo titulo="Seguridad de la cuenta" cerrar={fin}>{paso === 'activar' ? <Activar listo={fin} volver={no} />
    : paso === 'quitar' ? <form className="pila" style={{ gap: 14 }} onSubmit={quitar}>{e && <Nota c="mal">{e}</Nota>}<p>Confirma que eres tú. Después podrás registrar el teléfono nuevo.</p><Campo t="Contraseña"><input required type="password" autoComplete="current-password" value={k} onChange={x => setK(x.target.value)} /></Campo><Campo t="Código actual o de respaldo"><input required autoComplete="one-time-code" value={c} onChange={x => setC(x.target.value)} /></Campo><div className="acciones" style={{ margin: 0 }}>{no}<button className="btn p" disabled={oc}>Continuar</button></div></form>
      : <div className="pila" style={{ gap: 14 }}>{yo.totp_activo ? <Nota titulo="Tu cuenta pide código de verificación">Además de la contraseña, necesitas el código de tu teléfono.</Nota> : <Nota c="aviso" titulo="Tu cuenta solo usa contraseña">Agrega un código de tu teléfono para que nadie más pueda entrar, aunque sepa tu contraseña.</Nota>}<p className="sub">La sesión se cierra sola después de {yo.minutos_inactividad ?? 15} minutos sin uso.</p><div className="acciones" style={{ margin: 0 }}>{no}<button type="button" className="btn p" onClick={() => setPaso(yo.totp_activo ? 'quitar' : 'activar')}>{yo.totp_activo ? 'Cambiar de teléfono' : 'Activar código'}</button></div></div>}</Dialogo>
}
