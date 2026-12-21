// Colores aproximados del uniforme titular (y uno alternativo) de cada selección, sin escudos ni marcas.
export interface Uniforme {
  camiseta: string
  detalle: string // mangas / franjas
  short: string
  medias: string
  franjas?: boolean // camiseta a rayas verticales (Argentina, Uruguay no)
  cuadros?: boolean // cuadros (Croacia)
}

const u = (camiseta: string, short: string, medias: string, detalle = camiseta, extra: Partial<Uniforme> = {}): Uniforme =>
  ({ camiseta, detalle, short, medias, ...extra })

const BLANCO = '#f4f4f2'
const NEGRO = '#1d1d22'
const ROJO = '#d7192d'
const AZUL = '#1f3f9a'
const MARINO = '#14204a'
const VERDE = '#127a3a'
const AMARILLO = '#ffd100'

export const UNIFORMES: Record<string, [Uniforme, Uniforme]> = {
  Albania: [u(ROJO, NEGRO, ROJO, NEGRO), u(BLANCO, BLANCO, BLANCO, ROJO)],
  Argentina: [u('#75aadb', NEGRO, BLANCO, BLANCO, { franjas: true }), u('#3b2a6b', '#3b2a6b', '#3b2a6b')],
  Australia: [u(AMARILLO, VERDE, AMARILLO, VERDE), u(VERDE, VERDE, VERDE)],
  Austria: [u(ROJO, BLANCO, ROJO), u(BLANCO, NEGRO, BLANCO)],
  Belgium: [u('#c8102e', '#c8102e', '#c8102e', NEGRO), u(BLANCO, BLANCO, BLANCO)],
  Brazil: [u(AMARILLO, '#1c4fb8', BLANCO, VERDE), u('#1c4fb8', BLANCO, '#1c4fb8')],
  Cameroon: [u(VERDE, ROJO, AMARILLO), u(BLANCO, BLANCO, BLANCO, VERDE)],
  Canada: [u(ROJO, ROJO, ROJO), u(BLANCO, BLANCO, BLANCO)],
  'Costa Rica': [u(ROJO, AZUL, BLANCO), u(BLANCO, BLANCO, BLANCO)],
  Croatia: [u(BLANCO, BLANCO, AZUL, ROJO, { cuadros: true }), u(MARINO, MARINO, MARINO)],
  'Czech Republic': [u(ROJO, BLANCO, AZUL), u(BLANCO, BLANCO, BLANCO)],
  Denmark: [u(ROJO, BLANCO, ROJO), u(BLANCO, BLANCO, BLANCO)],
  Ecuador: [u(AMARILLO, AZUL, ROJO, AZUL), u(AZUL, AZUL, AZUL, AMARILLO)],
  England: [u(BLANCO, MARINO, BLANCO, MARINO), u(ROJO, ROJO, ROJO)],
  Finland: [u(BLANCO, '#002f6c', BLANCO, '#002f6c'), u('#002f6c', '#002f6c', '#002f6c')],
  France: [u(MARINO, BLANCO, ROJO), u(BLANCO, BLANCO, BLANCO)],
  Georgia: [u(BLANCO, BLANCO, BLANCO, ROJO), u(ROJO, ROJO, ROJO)],
  Germany: [u(BLANCO, NEGRO, BLANCO, NEGRO), u(VERDE, VERDE, VERDE)],
  Ghana: [u(BLANCO, BLANCO, BLANCO, NEGRO), u(ROJO, ROJO, ROJO)],
  Hungary: [u(ROJO, BLANCO, VERDE), u(BLANCO, BLANCO, BLANCO)],
  Iran: [u(BLANCO, BLANCO, BLANCO, ROJO), u(ROJO, ROJO, ROJO)],
  Italy: [u('#0b56a5', BLANCO, '#0b56a5'), u(BLANCO, BLANCO, BLANCO)],
  Japan: [u(MARINO, MARINO, MARINO, '#2a62c9'), u(BLANCO, BLANCO, BLANCO)],
  Mexico: [u(VERDE, BLANCO, VERDE, ROJO), u(BLANCO, BLANCO, BLANCO)],
  Morocco: [u(ROJO, VERDE, ROJO, VERDE), u(BLANCO, BLANCO, BLANCO)],
  Netherlands: [u('#ff6c0b', '#ff6c0b', '#ff6c0b', NEGRO), u(MARINO, MARINO, MARINO)],
  'North Macedonia': [u(ROJO, ROJO, ROJO, AMARILLO), u(BLANCO, BLANCO, BLANCO)],
  Poland: [u(BLANCO, ROJO, BLANCO), u(ROJO, ROJO, ROJO)],
  Portugal: [u('#b3102a', VERDE, '#b3102a', VERDE), u(BLANCO, BLANCO, BLANCO)],
  Qatar: [u('#7a1035', BLANCO, '#7a1035'), u(BLANCO, BLANCO, BLANCO)],
  Romania: [u(AMARILLO, AMARILLO, AMARILLO, AZUL), u(AZUL, AZUL, AZUL)],
  Russia: [u(BLANCO, AZUL, ROJO), u(ROJO, ROJO, ROJO)],
  'Saudi Arabia': [u(BLANCO, BLANCO, BLANCO, VERDE), u(VERDE, VERDE, VERDE)],
  Scotland: [u(MARINO, BLANCO, MARINO), u(BLANCO, BLANCO, BLANCO)],
  Senegal: [u(BLANCO, BLANCO, BLANCO, VERDE), u(VERDE, VERDE, VERDE)],
  Serbia: [u(ROJO, AZUL, BLANCO), u(BLANCO, BLANCO, BLANCO)],
  Slovakia: [u(AZUL, AZUL, AZUL, BLANCO), u(BLANCO, BLANCO, BLANCO)],
  Slovenia: [u(BLANCO, BLANCO, BLANCO, VERDE), u(VERDE, VERDE, VERDE)],
  'South Korea': [u(ROJO, NEGRO, ROJO), u(BLANCO, BLANCO, BLANCO)],
  Spain: [u(ROJO, MARINO, MARINO, AMARILLO), u(BLANCO, BLANCO, BLANCO)],
  Sweden: [u(AMARILLO, AZUL, AMARILLO, AZUL), u(AZUL, AZUL, AZUL)],
  Switzerland: [u(ROJO, BLANCO, ROJO), u(BLANCO, BLANCO, BLANCO)],
  Tunisia: [u(BLANCO, BLANCO, BLANCO, ROJO), u(ROJO, ROJO, ROJO)],
  Turkey: [u(BLANCO, BLANCO, BLANCO, ROJO), u(ROJO, ROJO, ROJO)],
  Ukraine: [u(AMARILLO, AMARILLO, AMARILLO, AZUL), u(AZUL, AZUL, AZUL)],
  'United States': [u(BLANCO, AZUL, BLANCO, AZUL), u(MARINO, MARINO, MARINO)],
  Uruguay: [u('#5cb0e6', NEGRO, NEGRO), u(BLANCO, BLANCO, BLANCO)],
  Wales: [u(ROJO, ROJO, ROJO, VERDE), u(BLANCO, BLANCO, BLANCO)],
}

const ARQUERO_A = u('#2ccf6c', NEGRO, '#2ccf6c')
const ARQUERO_B = u('#9b5de5', NEGRO, '#9b5de5')
const GRIS = u('#8a8f98', '#4a4f58', '#8a8f98')

function rgb(c: string) {
  const n = parseInt(c.slice(1), 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}
function distancia(a: string, b: string) {
  const [x, y] = [rgb(a), rgb(b)]
  return Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2])
}

/** Uniformes del partido: el local usa el titular; el visitante cambia al alternativo si se parecen. */
export function uniformesDelPartido(local: string, visitante: string): [Uniforme, Uniforme] {
  const a = UNIFORMES[local]?.[0] ?? GRIS
  const [b1, b2] = UNIFORMES[visitante] ?? [GRIS, GRIS]
  const choca = (x: Uniforme, y: Uniforme) => distancia(x.camiseta, y.camiseta) < 120
  return [a, choca(a, b1) ? (choca(a, b2) ? GRIS : b2) : b1]
}

export const arqueros: [Uniforme, Uniforme] = [ARQUERO_A, ARQUERO_B]
