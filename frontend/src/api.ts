import { useCallback, useEffect, useState } from 'react'

export type Fila = Record<string, any>
export type Unidad = { id: number; nombre: string; clues: string; partida_id: number; partida: string }
export type Yo = { id: number; usuario: string; nombre: string; perfil: string; perfil_nombre: string; organizacion: string; alcance: string; debe_cambiar_clave: boolean; totp_activo?: boolean; exige_2fa?: boolean; minutos_inactividad?: number; permisos: string[]; unidades: Unidad[] }
export type Bien = { id: number; partida_id: number; renglon: number; clave: string; nombre: string; descripcion: string; unidad_medida: string; tipo: 'INSUMO' | 'SET' | 'EQUIPO'; requiere_autorizacion: boolean; maximo_contrato: number | null; activo: boolean; precio_unitario: number | null }
export type Proc = { id: number; partida_id: number; clave: string; nombre: string; area: string; area_nombre: string; activo: boolean; unidades: Record<string, number>; paquete: { bien_id: number; cantidad: number }[] }
export type Valor = { id: number; catalogo: string; clave: string; nombre: string; activo: boolean }
export type Catalogos = { bienes: Bien[]; procedimientos: Proc[]; areas: { clave: string; nombre: string }[]; partidas: { id: number; nombre: string }[]; contratos: { id: number; numero: string; partida_id: number }[]; listas: { clave: string; nombre: string }[]; valores: Record<string, Valor[]> }

export class ErrorApi extends Error { constructor(m: string, public codigo: number, public extra?: any) { super(m) } }

/* Actividad de la persona: teclado, ratón o toque. Las consultas automáticas no cuentan. Se comparte entre pestañas. */
let ultima = Date.now()
export const ultimaActividad = () => { try { return Math.max(ultima, Number(localStorage.getItem('sga_act')) || 0) } catch { return ultima } }
export const marcarActividad = () => { const ya = Date.now(); if (ya - ultima < 1000) return; ultima = ya; try { localStorage.setItem('sga_act', String(ya)) } catch { /* sin almacenamiento */ } }

export async function api<T = any>(ruta: string, metodo = 'GET', cuerpo?: unknown): Promise<T> {
  const forma = cuerpo instanceof FormData
  let r: Response
  try {
    r = await fetch('/api' + ruta, { method: metodo, headers: { 'x-sga': '1', ...(Date.now() - ultimaActividad() < 60000 ? { 'x-activa': '1' } : {}), ...(cuerpo && !forma ? { 'Content-Type': 'application/json' } : {}) }, body: forma ? cuerpo : cuerpo ? JSON.stringify(cuerpo) : undefined })
  } catch { throw new ErrorApi('Sin conexión con el servidor. Revisa el internet e intenta de nuevo', 0) }
  const d = await r.json().catch(() => ({}))
  if (!r.ok) {
    if (r.status === 401 && ruta !== '/entrar') window.dispatchEvent(new Event('sga:salir'))
    throw new ErrorApi(d.error ?? 'No se pudo completar la acción', r.status, d.extra)
  }
  return d
}

/** Carga una ruta y permite recargarla. Con ruta null no consulta. */
export function useDatos<T = any>(ruta: string | null) {
  const [e, set] = useState<{ ruta: string | null; datos?: T; error?: string }>({ ruta: null })
  const [v, setV] = useState(0)
  useEffect(() => {
    if (!ruta) return
    let vivo = true
    api<T>(ruta).then(datos => vivo && set({ ruta, datos })).catch(x => vivo && set({ ruta, error: x.message }))
    return () => { vivo = false }
  }, [ruta, v])
  const actual = e.ruta === ruta ? e : {} as typeof e
  return { datos: actual.datos, error: actual.error, recargar: useCallback(() => setV(x => x + 1), []) }
}

const Z = { timeZone: 'America/Mexico_City' } as const
export const fecha = (s?: string | null) => !s ? '—' : (s.length === 10 ? new Date(s + 'T12:00:00Z') : new Date(s)).toLocaleDateString('es-MX', { day: '2-digit', month: '2-digit', year: 'numeric', ...Z })
export const fechaHora = (s?: string | null) => !s ? '—' : new Date(s).toLocaleString('es-MX', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false, ...Z })
export const pesos = (n?: number | string | null) => n == null ? '—' : Number(n).toLocaleString('es-MX', { style: 'currency', currency: 'MXN' })
export const numero = (n: number) => n.toLocaleString('es-MX')
export const mes = (s: string) => new Date(s + '-15T12:00:00Z').toLocaleDateString('es-MX', { month: 'short', year: '2-digit', ...Z })
export const hoy = () => new Date().toLocaleDateString('en-CA', Z)
/** La hora capturada es siempre la del centro de México (UTC-6, sin horario de verano). */
export const conZona = (local: string) => local + ':00-06:00'
export const iniciales = (s: string) => s.replace(/^(Dra?|Téc|Lic|Ing)\.\s*/, '').split(' ').slice(0, 2).map(x => x[0]).join('').toUpperCase()
