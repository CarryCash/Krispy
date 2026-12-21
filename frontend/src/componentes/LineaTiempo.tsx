import type { Gol, PaseResumen } from '../tipos'

interface Props {
  pases: PaseResumen[]
  goles: Gol[]
  equipo: string
  seleccionado: string | null
  onSeleccionar: (id: string) => void
}

// Minuto decimal dentro del partido (StatsBomb cuenta el segundo tiempo desde el minuto 45).
const t = (e: { minuto: number; segundo: number }) => e.minuto + e.segundo / 60

/**
 * Franja del partido: cada pase de Ecuador es una marca; los que tienen fantasma son barras
 * cian cuya altura es el valor que se dejó en la mesa. Los goles aparecen arriba.
 * Clic en una barra abre esa jugada.
 */
export function LineaTiempo({ pases, goles, equipo, seleccionado, onSeleccionar }: Props) {
  if (!pases.length) return <div className="linea-tiempo vacia" />
  // los dos tiempos ocupan un ancho proporcional a su duración real (con descuento)
  const fin1 = Math.max(45, ...pases.filter((p) => p.periodo === 1).map(t), ...goles.filter((g) => g.periodo === 1).map(t))
  const fin2 = Math.max(90, ...pases.filter((p) => p.periodo === 2).map(t), ...goles.filter((g) => g.periodo === 2).map(t))
  const total = fin1 + (fin2 - 45)
  const pos = (e: { periodo: number; minuto: number; segundo: number }) =>
    ((e.periodo === 1 ? t(e) : fin1 + t(e) - 45) / total) * 100
  const maxGanancia = Math.max(...pases.map((p) => p.ganancia), 1e-6)
  const sel = pases.find((p) => p.id === seleccionado)
  const marcas = [0, 15, 30, 45, 60, 75, 90]

  return (
    <div className="linea-tiempo" aria-label="Línea de tiempo del partido">
      <div className="lt-pista">
        <div className="lt-medio" style={{ left: `${(fin1 / total) * 100}%` }} title="Entretiempo" />
        {goles.map((g, i) => (
          <div key={i} className={`lt-gol ${g.equipo === equipo ? 'propio' : 'rival'}`} style={{ left: `${pos(g)}%` }}
            title={`Gol ${g.minuto + 1}' · ${g.jugador} (${g.equipo})`}>
            <span>●</span>
          </div>
        ))}
        {pases.map((p) => {
          const fantasma = p.valor_fantasma !== null
          const alto = fantasma ? 18 + 82 * Math.sqrt(p.ganancia / maxGanancia) : 10
          return (
            <button key={p.id} className={`lt-pase ${fantasma ? 'con-fantasma' : ''} ${p.id === seleccionado ? 'activo' : ''}`}
              style={{ left: `${pos(p)}%`, height: `${alto}%` }}
              onClick={() => onSeleccionar(p.id)}
              title={`${p.minuto}' ${p.jugador}${fantasma ? ` · fantasma +${(p.ganancia * 100).toFixed(1)}` : ''}`}
              aria-label={`Minuto ${p.minuto}, ${p.jugador}`} />
          )
        })}
        {sel && <div className="lt-cursor" style={{ left: `${pos(sel)}%` }} />}
      </div>
      <div className="lt-escala">
        {marcas.map((m) => {
          const e = m <= 45 ? { periodo: 1, minuto: m, segundo: 0 } : { periodo: 2, minuto: m, segundo: 0 }
          return <span key={m} style={{ left: `${pos(e)}%` }}>{m}'</span>
        })}
      </div>
    </div>
  )
}

/** Marcador en el momento del pase, según los goles anteriores. */
export function marcadorEn(goles: Gol[], momento: { periodo: number; minuto: number; segundo: number }, local: string) {
  const antes = goles.filter((g) => g.periodo < momento.periodo
    || (g.periodo === momento.periodo && t(g) <= t(momento)))
  const l = antes.filter((g) => g.equipo === local).length
  return { local: l, visitante: antes.length - l }
}
