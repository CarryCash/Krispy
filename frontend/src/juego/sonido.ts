// Sonidos sintetizados en el navegador (Web Audio, sin archivos) y narrador con la voz del sistema
// (speechSynthesis). Todo se puede silenciar; la preferencia se guarda en el navegador.

let ctx: AudioContext | null = null
let activo = localStorage.getItem('fantasma.sonido') !== 'no'

export const sonidoActivo = () => activo
export function alternarSonido() {
  activo = !activo
  localStorage.setItem('fantasma.sonido', activo ? 'si' : 'no')
  if (!activo) window.speechSynthesis?.cancel()
  return activo
}

function audio(): AudioContext | null {
  if (!activo) return null
  if (!ctx) ctx = new AudioContext()
  if (ctx.state === 'suspended') void ctx.resume()
  return ctx
}

function ruido(a: AudioContext, segundos: number) {
  const b = a.createBuffer(1, a.sampleRate * segundos, a.sampleRate)
  const d = b.getChannelData(0)
  for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1
  const s = a.createBufferSource()
  s.buffer = b
  return s
}

function envolvente(a: AudioContext, g: GainNode, ataque: number, max: number, dur: number) {
  const t = a.currentTime
  g.gain.setValueAtTime(0.0001, t)
  g.gain.exponentialRampToValueAtTime(max, t + ataque)
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur)
}

export function silbato(largo = false) {
  const a = audio(); if (!a) return
  const veces = largo ? [0, 0.32, 0.64] : [0]
  for (const ini of veces) {
    const o = a.createOscillator(), g = a.createGain(), lfo = a.createOscillator(), lg = a.createGain()
    o.frequency.value = 2900; lfo.frequency.value = 38; lg.gain.value = 90
    lfo.connect(lg).connect(o.frequency)
    o.connect(g).connect(a.destination)
    const t = a.currentTime + ini, d = largo ? 0.26 : 0.4
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.12, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + d)
    o.start(t); lfo.start(t); o.stop(t + d); lfo.stop(t + d)
  }
}

export function patada(fuerte = false) {
  const a = audio(); if (!a) return
  const s = ruido(a, 0.12), f = a.createBiquadFilter(), g = a.createGain()
  f.type = 'lowpass'; f.frequency.value = fuerte ? 900 : 600
  s.connect(f).connect(g).connect(a.destination)
  envolvente(a, g, 0.004, fuerte ? 0.9 : 0.5, 0.12)
  s.start()
}

/** Tribuna: ruido filtrado que crece (gol) o un "uuuh" que cae (ocasión perdida). */
export function tribuna(tipo: 'gol' | 'uuh' | 'murmullo') {
  const a = audio(); if (!a) return
  const dur = tipo === 'gol' ? 3.2 : tipo === 'uuh' ? 1.4 : 1
  const s = ruido(a, dur), f = a.createBiquadFilter(), g = a.createGain()
  f.type = 'bandpass'; f.Q.value = 0.7
  const t = a.currentTime
  if (tipo === 'gol') { f.frequency.setValueAtTime(700, t); f.frequency.linearRampToValueAtTime(1400, t + 0.6) }
  else if (tipo === 'uuh') { f.frequency.setValueAtTime(900, t); f.frequency.exponentialRampToValueAtTime(300, t + dur) }
  else f.frequency.value = 500
  s.connect(f).connect(g).connect(a.destination)
  envolvente(a, g, tipo === 'gol' ? 0.25 : 0.12, tipo === 'gol' ? 0.5 : 0.22, dur)
  s.start()
}

// ---------- narrador ----------
let voz: SpeechSynthesisVoice | null = null
const VOCES_HOMBRE = /\b(luis|jorge|gerardo|alvaro|álvaro|pablo|raul|raúl|diego|juan|carlos|andres|andrés|tomas|tomás|gonzalo|mateo|sebastian|sebastián|emilio|federico|lorenzo|alex|male|hombre)\b/i
export const nombreVoz = () => voz?.name ?? 'sin voz' 
function elegirVoz() {
  const vs = window.speechSynthesis?.getVoices() ?? []
  const es = vs.filter((v) => v.lang.toLowerCase().startsWith('es'))
  // voz de hombre: los nombres dependen del sistema (Windows, Edge, Android, Apple). Primero las
  // "naturales" de Latinoamérica (Edge trae una de Ecuador), luego cualquier voz de hombre en español
  const hombre = (v: SpeechSynthesisVoice) => VOCES_HOMBRE.test(v.name)
  const latam = (v: SpeechSynthesisVoice) => /es[-_](419|MX|US|EC|CO|AR|PE|CL|VE|GT)/i.test(v.lang)
  voz = es.find((v) => hombre(v) && /natural|online/i.test(v.name) && latam(v))
    ?? es.find((v) => hombre(v) && latam(v)) ?? es.find(hombre)
    ?? es.find(latam) ?? es[0] ?? null
}
if (typeof window !== 'undefined' && window.speechSynthesis) {
  elegirVoz()
  window.speechSynthesis.onvoiceschanged = elegirVoz
}

/** Dice la frase en voz alta (si hay sonido). Corta la anterior: el narrador va al ritmo del juego. */
export function narrar(texto: string, emocion = false) {
  if (!activo || !window.speechSynthesis) return
  window.speechSynthesis.cancel()
  const u = new SpeechSynthesisUtterance(texto)
  if (voz) u.voice = voz
  u.lang = voz?.lang ?? 'es-419'
  // relator: rápido siempre y más agudo y fuerte en las jugadas de peligro
  u.rate = emocion ? 1.3 : 1.18
  u.pitch = emocion ? 1.25 : 1.05
  u.volume = 1
  window.speechSynthesis.speak(u)
}

const una = <T,>(xs: T[]) => xs[Math.floor(Math.random() * xs.length)]

/** Frases del narrador. Los números (probabilidades) los pone el modelo; el narrador solo los cuenta. */
export const frases = {
  inicio: (equipo: string, jugador: string) => una([
    `¡Arranca el ataque de ${equipo}! La tiene ${jugador}.`,
    `${equipo} sale jugando. Pelota para ${jugador}.`,
    `Atención, ataca ${equipo}. ${jugador} con el balón.`,
  ]),
  ahora: (jugador: string) => una([`Ahora la tiene ${jugador}.`, `Recibe ${jugador}.`, `Controla ${jugador}.`]),
  pase: (jugador: string, p: number) => una([
    `${jugador} toca… ${p}% de que llegue.`,
    `Pase de ${jugador}, el modelo le da ${p}%.`,
    `${jugador} busca a su compañero… ${p}%.`,
  ]),
  alto: (jugador: string, p: number) => una([
    `¡${jugador} la levanta por arriba! ${p}%.`,
    `Pelota bombeada de ${jugador}… ${p}% de que llegue.`,
  ]),
  espacio: (jugador: string, p: number) => una([
    `¡${jugador} la mete al espacio! ${p}% de que llegue.`,
    `¡Pelota en profundidad de ${jugador}! ${p}%.`,
  ]),
  llega: () => una(['¡Llega!', '¡Bien jugado!', '¡Pasa la línea!', 'Recibe sin problemas.']),
  cortada: () => una(['¡La cortaron!', '¡Intercepción!', '¡Se la roban!', 'No llegó, recupera el rival.']),
  tiro: (jugador: string, xg: number) => una([
    `¡${jugador} saca el remate! ${xg}% de gol…`,
    `¡Le pega ${jugador}! ${xg}%…`,
    `¡Dispara ${jugador}!`,
  ]),
  gol: (equipo: string) => una([
    `¡Gooool, gooool, gooooool! ¡Gol de ${equipo}!`,
    `¡Golazo, golazo! ¡Qué golazo de ${equipo}, señores!`,
    `¡Adentro, adentro! ¡Gooool de ${equipo}!`,
    `¡No lo puedo creer! ¡Gol de ${equipo}!`,
  ]),
  atajada: () => una(['¡Uuuuh! ¡Atajó el arquero!', '¡Qué atajada, qué atajada!', '¡Uuuh, por poquito! ¡Se salvó el arco!', '¡Nooo! ¡Afuera por nada!']),
  presion: () => una(['¡Lo presionan y la pierde!', '¡Se le vino el rival encima!', 'Tardó demasiado y se la quitan.']),
  sinSalida: () => 'La IA no encuentra salida.',
}
