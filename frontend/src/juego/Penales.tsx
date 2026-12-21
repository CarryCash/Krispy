import { useEffect, useRef, useState } from 'react'
import { Balon, Munequito } from './Munequito'
import { narrar, patada, silbato, tribuna } from './sonido'
import { arqueros, type Uniforme } from './uniformes'
import type { DatosPenales, Penal, Zona } from './tipos'

// Tanda de penales. Lo real: cuánto se patea a cada lado y cuántos se van afuera (204 penales de
// StatsBomb). La regla del juego: el arquero solo ataja si adivina la zona, con una probabilidad
// calibrada para que, adivinando al azar, la conversión sea la real (67%).
// La IA aprende de TUS penales (guardados en este navegador): se tira adonde más pateas y patea
// adonde menos te tiras.

const ZONAS: Zona[] = ['izquierda', 'centro', 'derecha']
const X: Record<Zona, number> = { izquierda: -2.6, centro: 0, derecha: 2.6 }
const SEGUNDOS_ARQUERO = 4
const dormir = (ms: number) => new Promise((r) => setTimeout(r, ms))

function historial(clave: string): Record<Zona, number> {
  return JSON.parse(localStorage.getItem(clave) ?? '{"izquierda":0,"centro":0,"derecha":0}')
}
function anotar(clave: string, z: Zona) {
  const h = historial(clave); h[z]++
  localStorage.setItem(clave, JSON.stringify(h))
}
function sortear(pesos: Record<Zona, number>): Zona {
  const total = ZONAS.reduce((s, z) => s + pesos[z], 0)
  let r = Math.random() * total
  for (const z of ZONAS) { r -= pesos[z]; if (r <= 0) return z }
  return 'centro'
}

/** La IA de arquero: lo real (frecuencias de StatsBomb) como punto de partida, más lo que has pateado tú. */
function iaArquero(d: DatosPenales): Zona {
  const h = historial('fantasma.penales.tiros')
  return sortear(Object.fromEntries(ZONAS.map((z) => [z, d.zonas[z].frecuencia * 6 + h[z]])) as Record<Zona, number>)
}

/** La IA de pateadora: elige la zona con más probabilidad de gol contra adonde sueles tirarte. */
function iaPateador(d: DatosPenales): Zona {
  const h = historial('fantasma.penales.atajadas')
  const total = ZONAS.reduce((s, z) => s + h[z], 0)
  const pGol = (z: Zona) => (1 - d.zonas[z].fuera) * (1 - ((h[z] + 2) / (total + 6)) * d.ataja_si_adivina)
  // elección suave (no siempre la misma, para que no se pueda adivinar)
  return sortear(Object.fromEntries(ZONAS.map((z) => [z, Math.exp(pGol(z) / 0.06)])) as Record<Zona, number>)
}

function resultado(d: DatosPenales, tiro: Zona, arquero: Zona): Penal['resultado'] {
  if (Math.random() < d.zonas[tiro].fuera) return 'fuera'
  if (tiro === arquero && Math.random() < d.ataja_si_adivina) return 'atajada'
  return 'gol'
}

interface Props {
  datos: DatosPenales
  kitMio: Uniforme
  kitRival: Uniforme
  equipoMio: string
  equipoRival: string
  onFin: (serie: Penal[]) => void
}

export function Penales({ datos, kitMio, kitRival, equipoMio, equipoRival, onFin }: Props) {
  const [serie, setSerie] = useState<Penal[]>([])
  const [turno, setTurno] = useState<'tu' | 'modelo'>('tu')
  const [esperando, setEsperando] = useState<'patear' | 'atajar' | null>(null)
  const [balon, setBalon] = useState<{ x: number; y: number; s: number }>({ x: 0, y: 3.6, s: 1 })
  const [arquero, setArquero] = useState<Zona | null>(null)
  const [texto, setTexto] = useState('Tanda de penales')
  const elegir = useRef<((z: Zona | null) => void) | null>(null)
  const vivo = useRef(true)

  useEffect(() => {
    vivo.current = true
    void jugar()
    return () => { vivo.current = false }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // si eres arquero y no eliges a tiempo, te quedas al centro
  useEffect(() => {
    if (esperando !== 'atajar') return
    const t = setTimeout(() => elegir.current?.(null), SEGUNDOS_ARQUERO * 1000)
    return () => clearTimeout(t)
  }, [esperando])

  async function jugar() {
    silbato(); narrar('¡Vamos a los penales!', true)
    const s: Penal[] = []
    for (let i = 0; ; i++) {
      const quien = i % 2 === 0 ? 'tu' : 'modelo'
      const ronda = Math.floor(i / 2)
      setTurno(quien); setArquero(null); setBalon({ x: 0, y: 3.6, s: 1 })
      let tiro: Zona, ataja: Zona
      if (quien === 'tu') {
        setTexto('Te toca patear: toca una zona del arco')
        setEsperando('patear')
        tiro = (await new Promise<Zona | null>((r) => { elegir.current = r })) ?? 'centro'
        anotar('fantasma.penales.tiros', tiro)
        ataja = iaArquero(datos)
      } else {
        setTexto(`Patea la IA. ¡Tírate a un lado! (${SEGUNDOS_ARQUERO} s)`)
        await dormir(400)
        setEsperando('atajar')
        ataja = (await new Promise<Zona | null>((r) => { elegir.current = r })) ?? 'centro'
        if (ataja !== 'centro') anotar('fantasma.penales.atajadas', ataja)
        tiro = iaPateador(datos)
      }
      setEsperando(null)
      if (!vivo.current) return
      const r = resultado(datos, tiro, ataja)
      patada(true)
      setArquero(ataja)
      setBalon({ x: X[tiro] * (r === 'fuera' ? 1.5 : 1), y: r === 'fuera' ? -4.6 : -1.2 - Math.random() * 1.2, s: 0.55 })
      await dormir(650)
      s.push({ quien, resultado: r })
      setSerie([...s])
      const deQuien = quien === 'tu' ? equipoMio : equipoRival
      if (r === 'gol') { tribuna('gol'); setTexto(`¡Gol de ${deQuien}!`); narrar(`¡Gol de ${deQuien}!`, true) }
      else { tribuna('uuh'); const t = r === 'atajada' ? '¡Atajada!' : '¡Afuera!'; setTexto(t); narrar(t, true) }
      await dormir(1500)
      // ¿se terminó?
      const g = (q: 'tu' | 'modelo') => s.filter((p) => p.quien === q && p.resultado === 'gol').length
      const n = (q: 'tu' | 'modelo') => s.filter((p) => p.quien === q).length
      const quedan = (q: 'tu' | 'modelo') => Math.max(0, 5 - n(q))
      const fin = ronda < 5
        ? g('tu') + quedan('tu') < g('modelo') || g('modelo') + quedan('modelo') < g('tu')
        : n('tu') === n('modelo') && g('tu') !== g('modelo')
      if (fin || (ronda >= 4 && n('tu') === n('modelo') && g('tu') !== g('modelo'))) {
        silbato(true)
        onFin(s)
        return
      }
    }
  }

  const golesDe = (q: 'tu' | 'modelo') => serie.filter((p) => p.quien === q).map((p, i) => (
    <i key={i} className={p.resultado === 'gol' ? 'si' : 'no'}>{p.resultado === 'gol' ? '●' : '✕'}</i>
  ))
  const kitArquero = turno === 'tu' ? arqueros[1] : arqueros[0]
  const kitPateador = turno === 'tu' ? kitMio : kitRival

  return (
    <div className="penales">
      <div className="penales-marcador">
        <span>{equipoMio} (tú)</span><span className="serie">{golesDe('tu')}</span>
        <span>IA ({equipoRival})</span><span className="serie">{golesDe('modelo')}</span>
      </div>
      <div className="penales-texto">{texto}</div>
      <svg viewBox="-9 -7.5 18 13" className="penales-cancha">
        <rect x={-9} y={-7.5} width={18} height={13} fill="#277a34" />
        <rect x={-9} y={-0.2} width={18} height={6} fill="#2f8f3e" />
        {/* arco 7,32 x 2,44 m */}
        <rect x={-3.66} y={-2.44} width={7.32} height={2.44} fill="url(#red-penal)" stroke="#fff" strokeWidth={0.14} />
        <defs>
          <pattern id="red-penal" width={0.4} height={0.4} patternUnits="userSpaceOnUse">
            <path d="M 0 0 L 0.4 0.4 M 0.4 0 L 0 0.4" stroke="rgba(255,255,255,.35)" strokeWidth={0.03} />
          </pattern>
        </defs>
        <line x1={-9} y1={0} x2={9} y2={0} stroke="#fff" strokeWidth={0.06} />
        {/* arquero */}
        <g style={{ transform: `translate(${arquero ? X[arquero] : 0}px, 0px) rotate(${arquero === 'izquierda' ? -55 : arquero === 'derecha' ? 55 : 0}deg)`, transition: 'transform .45s ease-out' }}>
          <g transform="scale(0.62)"><Munequito uniforme={kitArquero} semilla={11} /></g>
        </g>
        {/* pateador y balón */}
        <g transform="translate(-1.2 4.6) scale(0.9)"><Munequito uniforme={kitPateador} semilla={turno === 'tu' ? 3 : 9} /></g>
        <g style={{ transform: `translate(${balon.x}px, ${balon.y}px) scale(${balon.s})`, transition: 'transform .55s ease-out' }}>
          <Balon r={0.35} />
        </g>
        {/* zonas para elegir */}
        {esperando && ZONAS.map((z) => (
          <g key={z} className="zona-penal" onClick={() => elegir.current?.(z)}>
            <rect x={X[z] - 1.2} y={-2.4} width={2.4} height={2.4} rx={0.2} />
            <text x={X[z]} y={-0.9}>{esperando === 'patear' ? '◎' : '✋'}</text>
          </g>
        ))}
      </svg>
      <p className="tenue pequeno">Penales reales de StatsBomb: {Math.round(datos.conversion * 100)}% terminan en gol. La IA recuerda adónde pateas y adónde te tiras.</p>
    </div>
  )
}
