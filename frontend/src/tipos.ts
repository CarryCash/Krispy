export type Punto = [number, number]

// cómo se conoce adónde iba el pase: posición real en la foto o estimación
export type Destino = 'receptor' | 'punto_final' | 'estimado'
export type Altura = 'raso' | 'bajo' | 'alto'

export interface Gol {
  periodo: number
  minuto: number
  segundo: number
  equipo: string
  jugador: string
}

export interface Partido {
  id: number
  fecha: string
  local: string
  visitante: string
  goles_local: number
  goles_visitante: number
}

export interface PaseResumen {
  id: string
  periodo: number
  minuto: number
  segundo: number
  jugador: string
  receptor: string | null
  completo: boolean
  destino: Destino
  valor_real: number
  valor_fantasma: number | null
  ganancia: number
}

export interface Explicacion {
  variable: string
  texto: string
  valor: number
  efecto: number
}

export interface Opcion {
  x: number
  y: number
  p_exito: number
  xt: number
  xt_rival: number
  ataque: number
  riesgo: number
  valor: number
  perdida: Punto
  control: number // probabilidad de que Ecuador llegue primero al destino
  alto?: boolean // valorado como pase por arriba (modelo de pases altos)
  p_rango?: [number, number] | null // ±: remuestreo por partido + error de calibración en un torneo no visto
  explicacion?: Explicacion[]
}

export interface PaseDetalle {
  id: string
  periodo: number
  minuto: number
  segundo: number
  jugador: string
  receptor: string | null
  equipo: string
  completo: boolean
  destino: Destino
  altura: Altura
  origen: Punto
  fin_real: Punto
  area_visible: Punto[]
  companeros: Punto[]
  rivales: Punto[]
  real: Opcion
  opciones: Opcion[]
  fantasma: Opcion | null
  ganancia: number
  confianza: 'alta' | 'media' | 'baja' | null // ¿el veredicto aguanta si las probabilidades se mueven en su ±?
  posesion: number
  indice: number
}

export interface Espacio extends Opcion {
  ganancia: number
}

export interface PasoPosesion {
  id: string
  tipo: string
  equipo: string
  propio: boolean
  jugador: string | null
  periodo: number
  minuto: number
  segundo: number
  origen: Punto
  fin: Punto | null
  es_el_pase: boolean
  xg: number | null
  foto: boolean
  ecuador: Punto[]
  rival: Punto[]
  area_visible: Punto[]
}

export interface FilaJugador {
  jugador: string
  pases: number
  completados: number
  fantasmas: number
  ganancia_media: number
}

export interface Info {
  equipo: string
  margen: number
  metricas: {
    partidos_entrenamiento: number
    pases: number
    auc_por_partido: number
    brier: number
    brier_base: number
    auc_ecuador: number
  }
  version: { id: string; entrenado: string }
}

export interface GrillaXT {
  columnas: number
  filas: number
  grilla: number[][]
}

// zonas de influencia: probabilidad de que el equipo con el balón llegue primero (null = fuera de cámara)
export interface MapaControl {
  paso: number
  columnas: number
  filas: number
  grilla: (number | null)[][]
}

export type Capa = 'ninguna' | 'control' | 'xt'

export interface FilaRanking {
  puesto: number
  equipo: string
  original: string
  etapa: string
  partidos: number
  pases: number
  sobre_esperado: number // centésimas de xG por pase sobre lo normal para su zona; negativo = mejor
  ic95: [number, number]
  perdido_por_pase: number
  pct_fantasma: number
  puesto_rango: [number, number]
}

export interface Ranking {
  metrica: string
  fuente: string
  spearman_con_etapa: number
  equipos: FilaRanking[]
}
