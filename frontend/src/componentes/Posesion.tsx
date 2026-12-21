import { useEffect, useState } from 'react'
import type { PasoPosesion } from '../tipos'

interface Props {
  pasos: PasoPosesion[]
  indice: number | null // null = se muestra el pase analizado (con el fantasma)
  onIndice: (i: number | null) => void
}

/**
 * Recorre la posesión evento por evento. Cada paso es una foto suelta (StatsBomb 360),
 * no un video: entre una foto y la siguiente no sabemos cómo se movieron los jugadores.
 */
export function Posesion({ pasos, indice, onIndice }: Props) {
  const [reproduciendo, setReproduciendo] = useState(false)
  const delPase = pasos.findIndex((p) => p.es_el_pase)
  const actual = indice ?? delPase

  useEffect(() => {
    if (!reproduciendo) return
    const t = setTimeout(() => {
      if (actual >= pasos.length - 1) { setReproduciendo(false); return }
      const sig = actual + 1
      onIndice(sig === delPase ? null : sig)
    }, 1100)
    return () => clearTimeout(t)
  }, [reproduciendo, actual, pasos.length, delPase, onIndice])

  if (pasos.length < 2) return null
  const ir = (i: number) => {
    const j = Math.max(0, Math.min(pasos.length - 1, i))
    onIndice(j === delPase ? null : j)
  }
  const p = pasos[actual]

  return (
    <div className="posesion">
      <div className="pos-cabecera">
        <span className="pos-titulo">Posesión · {pasos.length} eventos</span>
        <div className="pos-botones">
          <button onClick={() => { setReproduciendo(false); ir(0) }} aria-label="Inicio de la posesión" title="Inicio">⏮</button>
          <button onClick={() => { setReproduciendo(false); ir(actual - 1) }} aria-label="Evento anterior" title="Anterior (←)">‹</button>
          <button className="pos-play" onClick={() => {
            if (!reproduciendo && actual >= pasos.length - 1) ir(0)
            setReproduciendo(!reproduciendo)
          }} aria-label={reproduciendo ? 'Pausa' : 'Reproducir'}>{reproduciendo ? '❚❚' : '▶'}</button>
          <button onClick={() => { setReproduciendo(false); ir(actual + 1) }} aria-label="Evento siguiente" title="Siguiente (→)">›</button>
          <button onClick={() => { setReproduciendo(false); onIndice(null) }} disabled={indice === null}
            className="pos-volver" title="Volver al pase analizado">◎ Pase analizado</button>
        </div>
        <span className="pos-estado">
          {actual + 1}/{pasos.length} · {p.minuto}:{String(p.segundo).padStart(2, '0')} · <b className={p.propio ? '' : 'de-rival'}>{p.tipo}</b>
          {p.jugador && ` · ${p.jugador}`}
        </span>
      </div>
      <div className="pos-pista" role="group" aria-label="Eventos de la posesión">
        {pasos.map((e, i) => (
          <button key={e.id} onClick={() => { setReproduciendo(false); ir(i) }}
            className={`pos-evento ${e.propio ? 'propio' : 'rival'} ${e.es_el_pase ? 'el-pase' : ''} ${i === actual ? 'activo' : ''} ${e.foto ? '' : 'sin-foto'}`}
            title={`${e.minuto}:${String(e.segundo).padStart(2, '0')} ${e.tipo}${e.jugador ? ` · ${e.jugador}` : ''}${e.foto ? '' : ' (sin foto 360)'}`} />
        ))}
      </div>
    </div>
  )
}
