export type P = [number, number]

export interface EquipoJuego { original: string; nombre: string; situaciones: number }

export interface OpcionJuego {
  x: number
  y: number
  p_exito: number
  valor: number
  perdida: P
}

export interface SituacionJuego {
  partido: number
  id: string
  equipo: string
  origen: P
  companeros: P[]
  rivales: P[]
  opciones: OpcionJuego[] // pases rasos a cada compañero
  altos: OpcionJuego[] // los mismos pases por arriba (modelo de pases altos)
  tiro: { xg: number }
  modelo: number | 'tiro' | 'espacio' | `alto:${number}` // lo que haría el modelo
  espacio: PaseEspacio | null // mejor pase al espacio según el modelo (experimental)
  jugador: string // quién tenía el balón en esa foto real
}

export interface PaseEspacio extends OpcionJuego { receptor: number; control?: number }
export type ValorPunto = ({ valido: true } & PaseEspacio) | { valido: false; motivo: string }

export type Zona = 'izquierda' | 'centro' | 'derecha'
export interface DatosPenales {
  penales: number
  conversion: number
  fuera: number
  ataja_si_adivina: number
  zonas: Record<Zona, { tiros: number; frecuencia: number; gol: number; fuera: number }>
}
export interface Penal { quien: 'tu' | 'modelo'; resultado: 'gol' | 'atajada' | 'fuera' }

// cómo terminó un ataque
export type Final = 'gol' | 'atajada' | 'perdida' | 'tiempo'
export const EMOJI: Record<Final, string> = { gol: '⚽', atajada: '🧤', perdida: '❌', tiempo: '⏱️' }
