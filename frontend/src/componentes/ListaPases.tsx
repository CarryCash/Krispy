import type { PaseResumen } from '../tipos'

interface Props {
  pases: PaseResumen[]
  seleccionado: string | null
  onSeleccionar: (id: string) => void
}

export function ListaPases({ pases, seleccionado, onSeleccionar }: Props) {
  if (pases.length === 0) return <p className="vacio">No hay pases con estos filtros.</p>
  return (
    <ul className="lista">
      {pases.map((p) => (
        <li key={p.id}>
          <button className={p.id === seleccionado ? 'activo' : ''} onClick={() => onSeleccionar(p.id)}>
            <span className="min">{p.minuto}'</span>
            <span className="quien">
              <b>{p.jugador}</b>
              <small>{p.completo ? `→ ${p.receptor ?? '¿?'}` : 'pase fallido'}</small>
            </span>
            {p.valor_fantasma !== null && <span className="insignia">+{(p.ganancia * 100).toFixed(1)}</span>}
          </button>
        </li>
      ))}
    </ul>
  )
}
