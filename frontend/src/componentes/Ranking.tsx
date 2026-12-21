import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Ranking as Datos } from '../tipos'

const c = (v: number) => `${v > 0 ? '+' : ''}${v.toFixed(2)}`

export function Ranking({ equipo }: { equipo: string }) {
  const [datos, setDatos] = useState<Datos | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { api.ranking().then(setDatos).catch(() => setError('Todavía no se calculó el ranking (python ranking_mundial.py).')) }, [])
  if (error) return <p className="vacio">{error}</p>
  if (!datos) return <p className="vacio">Cargando ranking…</p>

  const filas = datos.equipos
  const nuestro = filas.find((f) => f.original === equipo)
  const lim = Math.max(...filas.flatMap((f) => f.ic95.map(Math.abs)))
  const pos = (v: number) => 50 + (v / lim) * 48 // % del ancho, 0 al centro

  return (
    <div className="ranking">
      <div className="ranking-cabecera">
        <div>
          <span className="tenue">Mundial 2022 · 32 selecciones · {filas.reduce((s, f) => s + f.pases, 0).toLocaleString('es')} pases</span>
          <h2>¿Quién decidió mejor con el balón?</h2>
          <p className="tenue">Cuánto valor dejó en la mesa cada selección por pase, comparado con lo normal para un pase desde esa misma zona. A la izquierda, mejores decisiones. Las barras son el intervalo del 95%: si dos se superponen, no se puede decir cuál decidió mejor.</p>
        </div>
        {nuestro && (
          <div className="ranking-nuestro">
            <b>{nuestro.puesto}.º</b>
            <span>{nuestro.equipo} de 32</span>
            <i>puesto real entre el {nuestro.puesto_rango[0]}.º y el {nuestro.puesto_rango[1]}.º (90%)</i>
          </div>
        )}
      </div>

      <div className="ranking-tabla" role="table">
        <div className="ranking-fila encabezado" role="row">
          <span>#</span><span>Selección</span><span>Llegó a</span>
          <span className="ranking-eje"><i>← decide mejor</i><i>decide peor →</i></span>
          <span title="Centésimas de gol esperado por pase, sobre lo normal para su zona">Por pase</span>
          <span title="Pases donde había una opción claramente mejor (≥ 0,01)">Con fantasma</span>
          <span>Puesto posible</span>
        </div>
        {filas.map((f) => (
          <div key={f.original} role="row" className={`ranking-fila ${f.original === equipo ? 'nuestro' : ''}`}>
            <span className="tenue">{f.puesto}</span>
            <b>{f.equipo}</b>
            <span className={`etapa ${f.etapa === 'Grupos' ? 'tenue' : ''}`}>{f.etapa}</span>
            <span className="ranking-barra">
              <i className="cero" />
              <i className="ic" style={{ left: `${pos(f.ic95[0])}%`, width: `${pos(f.ic95[1]) - pos(f.ic95[0])}%` }} />
              <i className="punto" style={{ left: `${pos(f.sobre_esperado)}%` }} />
            </span>
            <span>{c(f.sobre_esperado)}</span>
            <span>{(f.pct_fantasma * 100).toFixed(1)}%</span>
            <span className="tenue">{f.puesto_rango[0]}–{f.puesto_rango[1]}</span>
          </div>
        ))}
      </div>
      <p className="tenue nota">
        {datos.fuente} Relación entre este ranking y la etapa alcanzada (Spearman): {datos.spearman_con_etapa.toFixed(2)}
        {datos.spearman_con_etapa < 0 ? ' (los que deciden mejor tienden a llegar más lejos)' : ''}. Es orientativo: con 3 a 7 partidos por selección, solo los extremos de la tabla se distinguen con claridad, y el modelo solo ve a los jugadores que captó la cámara.
      </p>
    </div>
  )
}
