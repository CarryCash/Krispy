import type { Uniforme } from './uniformes'

// Muñequito de caricatura dibujado en SVG. (0,0) son los pies; mide ~3,6 unidades de cancha
// (más grande que un jugador real a escala, para que se vea). Sin números en la espalda.

const PIELES = ['#f1c7a0', '#e0a979', '#c68650', '#9c6338', '#6f4425', '#f6d3b3']
const PELOS = ['#2b1b12', '#5a3a22', '#111111', '#a9672c', '#e2b35a', '#3a2a20']
const PEINADOS = 4

export function aspecto(semilla: number) {
  const s = Math.abs(Math.floor(semilla * 2654435761) % 1000)
  return { piel: PIELES[s % PIELES.length], pelo: PELOS[(s >> 3) % PELOS.length], peinado: (s >> 5) % PEINADOS }
}

interface Props {
  uniforme: Uniforme
  semilla: number
  corre?: boolean
  mira?: 1 | -1 // 1 = derecha
  festeja?: boolean
  triste?: boolean
}

export function Munequito({ uniforme: u, semilla, corre, mira = 1, festeja, triste }: Props) {
  const { piel, pelo, peinado } = aspecto(semilla)
  return (
    <g className={`muneco ${corre ? 'corre' : ''} ${festeja ? 'festeja' : ''} ${triste ? 'triste' : ''}`}>
      <ellipse cx={0} cy={0} rx={1.05} ry={0.33} className="sombra" />
      <g transform={`scale(${mira} 1)`}>
        <g className="cuerpo">
          {/* piernas (pivotan en la cadera) */}
          {[-0.3, 0.3].map((x, i) => (
            <g key={i} className={`pierna ${i ? 'der' : 'izq'}`}>
              <rect x={x - 0.17} y={-1.3} width={0.34} height={0.7} fill={piel} />
              <rect x={x - 0.19} y={-0.75} width={0.38} height={0.62} rx={0.08} fill={u.medias} />
              <ellipse cx={x + 0.12} cy={-0.1} rx={0.32} ry={0.17} fill="#1b1b22" />
            </g>
          ))}
          {/* short */}
          <rect x={-0.64} y={-1.58} width={1.28} height={0.55} rx={0.16} fill={u.short} />
          {/* brazos */}
          {[-1, 1].map((l) => (
            <g key={l} className={`brazo ${l < 0 ? 'izq' : 'der'}`}>
              <rect x={l * 0.78 - 0.16} y={-2.45} width={0.32} height={0.95} rx={0.15} fill={piel} />
              <rect x={l * 0.78 - 0.2} y={-2.58} width={0.4} height={0.42} rx={0.12} fill={u.detalle} />
            </g>
          ))}
          {/* camiseta */}
          <rect x={-0.7} y={-2.62} width={1.4} height={1.12} rx={0.28} fill={u.camiseta} />
          {u.franjas && [-0.32, 0.1].map((x) => <rect key={x} x={x} y={-2.6} width={0.22} height={1.08} fill={u.detalle} />)}
          {u.cuadros && [[-0.7, -2.62], [0, -2.62], [-0.35, -2.25], [0.35, -2.25], [-0.7, -1.88], [0, -1.88]].map(([x, y]) => (
            <rect key={`${x}${y}`} x={x} y={y} width={0.35} height={0.37} fill={u.detalle} />
          ))}
          <rect x={-0.7} y={-2.62} width={1.4} height={1.12} rx={0.28} fill="none" stroke="rgba(0,0,0,.25)" strokeWidth={0.06} />
          <path d="M -0.22 -2.62 L 0 -2.4 L 0.22 -2.62" fill="none" stroke={u.detalle === u.camiseta ? 'rgba(0,0,0,.25)' : u.detalle} strokeWidth={0.1} />
          {/* cabeza */}
          <rect x={-0.13} y={-2.82} width={0.26} height={0.25} fill={piel} />
          <circle cx={0} cy={-3.25} r={0.58} fill={piel} />
          <Pelo peinado={peinado} color={pelo} />
          <ellipse cx={0.56} cy={-3.2} rx={0.1} ry={0.15} fill={piel} />
          {/* cara (mira hacia donde corre) */}
          <circle cx={0.2} cy={-3.32} r={0.07} fill="#1b1b22" />
          <circle cx={0.42} cy={-3.32} r={0.07} fill="#1b1b22" />
          {triste
            ? <path d="M 0.17 -2.98 Q 0.31 -3.08 0.45 -2.98" fill="none" stroke="#1b1b22" strokeWidth={0.05} />
            : <path d="M 0.15 -3.08 Q 0.31 -2.92 0.47 -3.08" fill="none" stroke="#1b1b22" strokeWidth={0.05} />}
        </g>
      </g>
    </g>
  )
}

function Pelo({ peinado, color }: { peinado: number; color: string }) {
  switch (peinado) {
    case 0: return <path d="M -0.6 -3.2 Q -0.62 -3.95 0.05 -3.92 Q 0.6 -3.9 0.6 -3.42 Q 0.25 -3.62 -0.2 -3.5 Q -0.4 -3.4 -0.6 -3.2 Z" fill={color} />
    case 1: return <path d="M -0.62 -3.1 Q -0.7 -4.0 0 -3.98 Q 0.66 -3.98 0.6 -3.5 L 0.35 -3.62 L 0.18 -3.5 L 0 -3.66 Q -0.35 -3.5 -0.4 -3.2 Z" fill={color} />
    case 2: return (
      <g fill={color}>
        <circle cx={-0.2} cy={-3.72} r={0.32} /><circle cx={0.18} cy={-3.78} r={0.3} />
        <circle cx={-0.48} cy={-3.45} r={0.24} /><circle cx={0.45} cy={-3.6} r={0.2} />
      </g>
    )
    default: return <path d="M -0.58 -3.35 Q -0.5 -3.88 0 -3.86 Q 0.5 -3.86 0.58 -3.5 Q 0.1 -3.66 -0.58 -3.35 Z" fill={color} />
  }
}

/** Balón de caricatura (blanco con manchas). */
export function Balon({ r = 0.45 }: { r?: number }) {
  return (
    <g className="balon-juego">
      <ellipse cx={0} cy={r * 0.9} rx={r * 0.9} ry={r * 0.3} className="sombra" />
      <circle r={r} fill="#fafafa" stroke="#222" strokeWidth={0.06} />
      <path d={`M 0 ${-r * 0.35} l ${r * 0.33} ${r * 0.24} l ${-r * 0.13} ${r * 0.4} l ${-r * 0.4} 0 l ${-r * 0.13} ${-r * 0.4} Z`} fill="#222" />
      <circle cx={r * 0.72} cy={-r * 0.45} r={r * 0.16} fill="#222" />
      <circle cx={-r * 0.72} cy={-r * 0.45} r={r * 0.16} fill="#222" />
      <circle cx={0} cy={r * 0.82} r={r * 0.16} fill="#222" />
    </g>
  )
}
