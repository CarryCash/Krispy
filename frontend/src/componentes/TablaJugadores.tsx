import type { FilaJugador } from '../tipos'

export function TablaJugadores({ filas }: { filas: FilaJugador[] }) {
  return (
    <div className="tabla-caja">
      <table className="tabla">
        <thead>
          <tr><th>Jugador</th><th>Pases</th><th>Completados</th><th>Con fantasma</th><th>Valor dejado en la mesa</th></tr>
        </thead>
        <tbody>
          {filas.map((f) => (
            <tr key={f.jugador}>
              <td>{f.jugador}</td>
              <td>{f.pases}</td>
              <td>{Math.round((f.completados / f.pases) * 100)}%</td>
              <td>{f.fantasmas} ({Math.round((f.fantasmas / f.pases) * 100)}%)</td>
              <td>{(f.ganancia_media * 100).toFixed(2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="nota">
        Un solo partido es muy poco para calificar a alguien, y los defensas salen favorecidos porque cerca de su arco
        todas las opciones valen poco. Es una herramienta para revisar jugadas, no un ranking.
      </p>
    </div>
  )
}
