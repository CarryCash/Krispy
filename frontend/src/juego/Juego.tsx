import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import { Balon, Munequito } from './Munequito'
import { arqueros, uniformesDelPartido, UNIFORMES, type Uniforme } from './uniformes'
import { EMOJI, type DatosPenales, type EquipoJuego, type Final, type P, type PaseEspacio, type Penal, type SituacionJuego } from './tipos'
import { Penales } from './Penales'
import { alternarSonido, frases, narrar, patada, silbato, sonidoActivo, tribuna } from './sonido'

// ---- reglas del partido ----
const ATAQUES = 5            // por equipo, alternados (empiezas tú); si empatan en goles, gana el que generó más xG
const PASES_MAXIMOS = 6      // por ataque; después solo se puede tirar
const SEGUNDOS = 8           // para decidir
const L = 105, A = 68
const ESCALA = 1.7 // los muñequitos se dibujan más grandes que la escala real para que se vean
const ARCO: P = [L, A / 2]

type Quien = 'tu' | 'modelo'
type Fase = 'menu' | 'jugando' | 'penales' | 'fin'
type Decision = number | 'tiro' | 'tiempo' | { espacio: PaseEspacio } | { alto: number }
const SEGUNDOS_DEFENSA = 6
const MOVIMIENTO_DEFENSOR = 5 // m: lo que puede moverse cada defensor (misma regla que la API)
interface Figura { x: number; y: number; vis: boolean; corre: boolean; mira: 1 | -1; dur: number; festeja?: boolean; triste?: boolean }
type Figuras = Record<string, Figura>
interface Registro { quien: Quien; final: Final; xg: number }
interface Aviso { texto: string; tono: 'bien' | 'mal' | 'neutro' | 'modelo' }

const dormir = (ms: number) => new Promise((r) => setTimeout(r, ms))
const dist = (a: P, b: P) => Math.hypot(a[0] - b[0], a[1] - b[1])
const pct = (p: number) => `${Math.round(p * 100)}%`
const hoy = () => { const d = new Date(); return d.getFullYear() * 10000 + (d.getMonth() + 1) * 100 + d.getDate() }
const COMPLETA = { x: -6, y: -5, w: 117, h: 77 }
type Vista = typeof COMPLETA

/** Cámara: encuadra a los jugadores (mínimo 56 m de ancho), con la proporción de la cancha. */
function encuadrar(puntos: P[]): Vista {
  if (!puntos.length) return COMPLETA
  const xs = puntos.map((p) => p[0]), ys = puntos.map((p) => p[1])
  let x0 = Math.min(...xs) - 9, x1 = Math.max(...xs) + 9, y0 = Math.min(...ys) - 9, y1 = Math.max(...ys) + 5
  const prop = COMPLETA.w / COMPLETA.h
  let w = Math.max(x1 - x0, 56, (y1 - y0) * prop)
  let h = w / prop
  if (h > COMPLETA.h) { h = COMPLETA.h; w = h * prop }
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2
  x0 = Math.min(Math.max(cx - w / 2, COMPLETA.x), COMPLETA.x + COMPLETA.w - w)
  y0 = Math.min(Math.max(cy - h / 2, COMPLETA.y), COMPLETA.y + COMPLETA.h - h)
  return { x: x0, y: y0, w, h }
}

const ids = (lado: 'a' | 'd') => Array.from({ length: 11 }, (_, i) => `${lado}${i}`)

/** Asigna las figuras que ya están en la cancha a las posiciones de la nueva foto (la más cercana
 *  primero), para que cada muñequito camine a su nuevo sitio en vez de teletransportarse. */
function asignar(figs: Figuras, lado: 'a' | 'd', puntos: P[], forzado?: [string, number]): Figuras {
  const out: Figuras = {}
  const libres = new Set(ids(lado))
  const usados = new Set<number>()
  if (forzado) { out[forzado[0]] = { ...figs[forzado[0]], x: puntos[forzado[1]][0], y: puntos[forzado[1]][1], vis: true }; libres.delete(forzado[0]); usados.add(forzado[1]) }
  const pares: [number, string, number][] = []
  for (const id of libres) if (figs[id]?.vis) puntos.forEach((p, j) => !usados.has(j) && pares.push([dist([figs[id].x, figs[id].y], p), id, j]))
  pares.sort((x, y) => x[0] - y[0])
  for (const [, id, j] of pares) {
    if (!libres.has(id) || usados.has(j)) continue
    out[id] = { ...figs[id], x: puntos[j][0], y: puntos[j][1], vis: true }
    libres.delete(id); usados.add(j)
  }
  // los que sobran de la foto anterior desaparecen (fuera de cámara); los nuevos aparecen
  puntos.forEach((p, j) => {
    if (usados.has(j)) return
    const id = [...libres][0]
    libres.delete(id)
    out[id] = { x: p[0], y: p[1], vis: true, corre: false, mira: 1, dur: 0 }
  })
  for (const id of libres) out[id] = { ...(figs[id] ?? { x: 52, y: 34, corre: false, mira: 1, dur: 0 }), vis: false }
  return out
}

/** Arqueros. La foto real (360 de StatsBomb) solo trae a quien entraba en la cámara: el arquero
 *  rival casi siempre está, el propio casi nunca. Si no está, se dibuja uno en su arco. Es solo
 *  dibujo: el modelo de pases no lo usa, y el de tiros ya supone un arquero bajo el arco cuando la
 *  cámara no lo muestra. */
function conArqueros(figs: Figuras, rivales: P[], balon: P): Figuras {
  const out = { ...figs }
  const hayArquero = rivales.some((r) => dist(r, ARCO) < 9)
  const yd = A / 2 + Math.max(-2.5, Math.min(2.5, (balon[1] - A / 2) * 0.15))
  out.kd = { ...(figs.kd ?? { corre: false, mira: -1, dur: 0 }), x: L - 1.6, y: yd, vis: !hayArquero, mira: -1 }
  const ya = A / 2 + Math.max(-4, Math.min(4, (balon[1] - A / 2) * 0.12))
  out.ka = { ...(figs.ka ?? { corre: false, mira: 1, dur: 0 }), x: 7 + Math.max(0, (balon[0] - 52) * 0.12), y: ya, vis: true, mira: 1 }
  return out
}



export function Juego() {
  const [equipos, setEquipos] = useState<EquipoJuego[]>([])
  const [mio, setMio] = useState(() => localStorage.getItem('fantasma.equipo') ?? 'Ecuador')
  const [rival, setRival] = useState('Argentina')
  const [diario, setDiario] = useState(true)
  const [fase, setFase] = useState<Fase>('menu')
  const [registro, setRegistro] = useState<Registro[]>([])
  const [figs, setFigs] = useState<Figuras>({})
  // balón: destino, duración, altura máxima (m, pases por arriba) y curva lateral (m)
  const [balon, setBalon] = useState<{ x: number; y: number; dur: number; dueno: string | null; alto?: number; curva?: number }>({ x: 52, y: 34, dur: 0, dueno: null })
  const [bv, setBv] = useState({ x: 52, y: 34, h: 0 }) // dónde se dibuja el balón en cada cuadro
  const bvRef = useRef(bv)
  const [modoAlto, setModoAlto] = useState(false)
  const [defensa, setDefensa] = useState(false)
  const defensaRef = useRef<{ orig: P[]; mapa: Record<string, number> }>({ orig: [], mapa: {} })
  const terminarDefensa = useRef<(() => void) | null>(null)
  const arrastre = useRef<string | null>(null)
  const [sit, setSit] = useState<SituacionJuego | null>(null)
  const [ataca, setAtaca] = useState<Quien>('tu')
  const [turno, setTurno] = useState(false) // ¿esperando que el usuario decida?
  const [pasesHechos, setPasesHechos] = useState(0)
  const [aviso, setAviso] = useState<Aviso | null>(null)
  const [cartel, setCartel] = useState<string | null>(null)
  const [hover, setHover] = useState<number | null>(null)
  const [stats, setStats] = useState({ decisiones: 0, comoModelo: 0 })
  const [copiado, setCopiado] = useState(false)
  const decidir = useRef<((d: Decision) => void) | null>(null)
  const [datosPenales, setDatosPenales] = useState<DatosPenales | null>(null)
  const [penales, setPenales] = useState<Penal[]>([])
  const finPenales = useRef<((s: Penal[]) => void) | null>(null)
  const [sonido, setSonido] = useState(sonidoActivo())
  const svgRef = useRef<SVGSVGElement | null>(null)
  const vivo = useRef(true)
  const [camara, setCamara] = useState<Vista>(COMPLETA)
  const camaraRef = useRef<Vista>(COMPLETA)
  const figsRef = useRef<Figuras>({})
  const xgAtaque = useRef(0)
  useEffect(() => { figsRef.current = figs }, [figs])

  useEffect(() => {
    vivo.current = true // (en desarrollo React monta dos veces: hay que volver a encenderlo)
    api.juegoEquipos().then(setEquipos).catch(() => {})
    api.penales().then(setDatosPenales).catch(() => {})
    return () => { vivo.current = false }
  }, [])

  // reto del día: el rival (el modelo) y las jugadas son las mismas para todos ese día
  const semillaBase = useMemo(() => (diario ? hoy() : Math.floor(Math.random() * 1e8)), [diario, fase === 'menu'])  // eslint-disable-line react-hooks/exhaustive-deps
  const rivalDelDia = useMemo(() => {
    if (!equipos.length) return 'Argentina'
    const opciones = equipos.filter((e) => e.original !== mio)
    return opciones[hoy() % opciones.length].original
  }, [equipos, mio])
  const contra = diario ? rivalDelDia : rival
  const [kitMio, kitRival] = uniformesDelPartido(mio, contra)
  const nombre = (e: string) => equipos.find((x) => x.original === e)?.nombre ?? e
  const goles = (q: Quien) => registro.filter((r) => r.quien === q && r.final === 'gol').length
  const xg = (q: Quien) => registro.filter((r) => r.quien === q).reduce((t, r) => t + r.xg, 0)
  const golesPenal = (q: Quien) => penales.filter((p) => p.quien === q && p.resultado === 'gol').length
  // ganador: goles; si empatan, la tanda de penales
  const ganador: Quien | null = goles('tu') !== goles('modelo') ? (goles('tu') > goles('modelo') ? 'tu' : 'modelo')
    : penales.length ? (golesPenal('tu') > golesPenal('modelo') ? 'tu' : 'modelo') : null

  // ---------- un ataque completo ----------
  const jugarAtaque = useCallback(async (quien: Quien, n: number): Promise<Final> => {
    const equipo = quien === 'tu' ? mio : contra
    let s = await api.situacion(equipo, semillaBase * 100 + n * 10)
    let portador = 'a0'
    let base: Figuras = {}
    setFigs((f) => {
      base = conArqueros({ ...f, ...asignar(f, 'a', [s.origen, ...s.companeros], ['a0', 0]), ...asignar(f, 'd', s.rivales) }, s.rivales, s.origen)
      for (const k in base) base[k] = { ...base[k], dur: 900, corre: true, festeja: false, triste: false }
      return base
    })
    setBalon({ x: s.origen[0] + 1.3, y: s.origen[1], dur: 900, dueno: 'a0' })
    setSit(s); setAtaca(quien); setPasesHechos(0); setAviso(null)
    await dormir(950)
    setFigs((f) => Object.fromEntries(Object.entries(f).map(([k, v]) => [k, { ...v, corre: false }])))

    for (let hechos = 0; ; hechos++) {
      setPasesHechos(hechos)
      const sinPases = hechos >= PASES_MAXIMOS
      let d: Decision
      if (quien === 'tu') {
        setTurno(true)
        d = await new Promise((r) => { decidir.current = r })
        setTurno(false); setHover(null)
        if (d !== 'tiempo') {
          const coincide = d === s.modelo || (typeof d === 'object' && ('espacio' in d ? s.modelo === 'espacio' : s.modelo === `alto:${d.alto}`))
          setStats((x) => ({ decisiones: x.decisiones + 1, comoModelo: x.comoModelo + (coincide ? 1 : 0) }))
          const m = s.modelo
          setAviso({
            tono: coincide ? 'bien' : 'neutro',
            texto: coincide ? 'Lo mismo que habría hecho la IA.'
              : m === 'tiro' ? `La IA habría tirado (xG ${pct(s.tiro.xg)}).`
              : m === 'espacio' ? `La IA habría jugado al espacio (llega el ${pct(s.espacio?.p_exito ?? 0)}).`
              : typeof m === 'string' ? `La IA habría pasado por arriba (llega el ${pct(s.altos[Number(m.slice(5))].p_exito)}).`
              : `La IA habría pasado a otro compañero (llega el ${pct(s.opciones[m].p_exito)}).`,
          })
        }
      } else {
        // te toca defender: arrastra a tus defensores (hasta 5 m) y la IA decide con esas posiciones
        const mapa: Record<string, number> = {}
        for (const [k, v] of Object.entries(figsRef.current)) {
          if (k[0] !== 'd' || !v.vis) continue
          const j = s.rivales.findIndex((r) => dist(r, [v.x, v.y]) < 0.3)
          if (j >= 0) mapa[k] = j
        }
        defensaRef.current = { orig: s.rivales.map((r) => [r[0], r[1]] as P), mapa }
        setDefensa(true)
        await Promise.race([new Promise<void>((r) => { terminarDefensa.current = r }), dormir(SEGUNDOS_DEFENSA * 1000)])
        setDefensa(false); arrastre.current = null
        if (!vivo.current) return 'tiempo'
        const movidos: P[] = s.rivales.map((r, j) => {
          const id = Object.keys(mapa).find((k) => mapa[k] === j)
          const fg = id ? figsRef.current[id] : undefined
          return fg ? [fg.x, fg.y] : [r[0], r[1]]
        })
        if (movidos.some((p, j) => dist(p, s.rivales[j]) > 0.3)) {
          s = await api.defender(s.id, movidos, hechos)
          setSit(s)
        }
        await dormir(350)
        d = sinPases ? (s.tiro.xg > 0 ? 'tiro' : 'tiempo')
          : s.modelo === 'espacio' && s.espacio ? { espacio: s.espacio } : s.modelo === 'espacio' ? 'tiro'
          : typeof s.modelo === 'string' && s.modelo.startsWith('alto:') ? { alto: Number(s.modelo.slice(5)) } : s.modelo as number | 'tiro'
        setAviso({
          tono: 'modelo',
          texto: d === 'tiro' ? `La IA tira: ${pct(s.tiro.xg)} de que sea gol.`
            : d === 'tiempo' ? 'La IA no encuentra salida.'
            : typeof d === 'object' && 'alto' in d ? `La IA pasa por arriba: llega el ${pct(s.altos[d.alto].p_exito)} de las veces.`
            : typeof d === 'object' ? `La IA juega al espacio: llega el ${pct(d.espacio.p_exito)} de las veces.`
            : `La IA pasa: llega el ${pct(s.opciones[d].p_exito)} de las veces.`,
        })
        await dormir(500)
      }
      if (!vivo.current) return 'tiempo'

      if (d === 'tiempo') {
        // presión: el rival más cercano le roba el balón
        const [id, f] = Object.entries(figsRef.current).filter(([k, v]) => k[0] === 'd' && v.vis)
          .sort((x, y) => dist([x[1].x, x[1].y], s.origen) - dist([y[1].x, y[1].y], s.origen))[0] ?? []
        if (id && f) setFigs((g) => ({ ...g, [id]: { ...g[id], x: s.origen[0] + 1, y: s.origen[1], corre: true, dur: 600 } }))
        await dormir(650)
        narrar(quien === 'tu' ? frases.presion() : frases.sinSalida()); tribuna('uuh')
        setCartel(quien === 'tu' ? '¡Te presionaron!' : 'Se acabó el tiempo')
        return 'tiempo'
      }

      if (d === 'tiro') {
        xgAtaque.current = s.tiro.xg
        narrar(frases.tiro(s.jugador || 'el delantero', Math.round(s.tiro.xg * 100)), true); patada(true)
        const gol = Math.random() < s.tiro.xg
        const destino: P = [L + 0.8, A / 2 + (Math.random() * 6 - 3)]
        // el arquero (rival más cercano al arco) se lanza
        setFigs((g) => {
          const arq = Object.entries(g).filter(([k, v]) => (k[0] === 'd' || k === 'kd') && v.vis).sort((x, y) => dist([x[1].x, x[1].y], ARCO) - dist([y[1].x, y[1].y], ARCO))[0]
          if (!arq || dist([arq[1].x, arq[1].y], ARCO) > 12) return g
          const y = gol ? arq[1].y + (destino[1] > arq[1].y ? -1.2 : 1.2) : destino[1]
          return { ...g, [arq[0]]: { ...arq[1], x: L - 1.5, y, corre: true, dur: 500 } }
        })
        const t = Math.min(1100, Math.max(400, dist(s.origen, destino) * 38))
        setBalon({ x: gol ? destino[0] : L - 1.2, y: destino[1], dur: t, dueno: null })
        await dormir(t + 150)
        setFigs((g) => Object.fromEntries(Object.entries(g).map(([k, v]) => [k, { ...v, corre: false, festeja: gol && k[0] === 'a', triste: gol && k[0] === 'd' }])))
        setCartel(gol ? '¡GOOOOL!' : '¡Atajada!')
        await dormir(700)
        if (gol) { tribuna('gol'); narrar(frases.gol(nombre(equipo)), true) } else { tribuna('uuh'); narrar(frases.atajada(), true) }
        return gol ? 'gol' : 'atajada'
      }

      // pase: a los pies de un compañero o al espacio (y el compañero más cercano corre a buscarla)
      const esAlto = typeof d === 'object' && 'alto' in d
      const alEspacio = typeof d === 'object' && 'espacio' in d
      const o: PaseEspacio = typeof d === 'object' ? ('alto' in d ? { ...s.altos[d.alto], receptor: d.alto } : d.espacio) : { ...s.opciones[d], receptor: d }
      const desde: P = s.companeros[o.receptor] ?? [o.x, o.y]
      const llega = Math.random() < o.p_exito
      const quien_ = s.jugador || 'el volante', pc = Math.round(o.p_exito * 100)
      narrar(alEspacio ? frases.espacio(quien_, pc) : esAlto ? frases.alto(quien_, pc) : frases.pase(quien_, pc))
      patada(esAlto)
      const fin: P = llega ? [o.x, o.y] : o.perdida
      const largo = dist(s.origen, fin)
      const t = Math.min(esAlto ? 1700 : 1300, Math.max(450, largo * (esAlto ? 55 : 45)))
      // por arriba: el balón sube y hace curva hacia el lado contrario del rival más cercano a la mitad del camino
      let curva = 0
      if (esAlto) {
        const medio: P = [(s.origen[0] + fin[0]) / 2, (s.origen[1] + fin[1]) / 2]
        const r = [...s.rivales].sort((x, y) => dist(x, medio) - dist(y, medio))[0]
        const lado = r ? Math.sign((fin[0] - s.origen[0]) * (r[1] - s.origen[1]) - (fin[1] - s.origen[1]) * (r[0] - s.origen[0])) || 1 : 1
        curva = -lado * Math.min(6, largo * 0.15)
      }
      let idReceptor = ''
      setFigs((g) => {
        const nuevo = { ...g }
        // el receptor: la figura atacante que está en ese punto
        const at = Object.entries(g).filter(([k, v]) => k[0] === 'a' && v.vis && k !== portador)
          .sort((x, y) => dist([x[1].x, x[1].y], desde) - dist([y[1].x, y[1].y], desde))[0]
        if (at) {
          idReceptor = at[0]
          // al espacio, el receptor corre hacia donde va el balón
          const meta: P = alEspacio ? (llega ? [o.x, o.y] : [at[1].x + (o.x - at[1].x) * 0.7, at[1].y + (o.y - at[1].y) * 0.7]) : [at[1].x, at[1].y]
          nuevo[at[0]] = { ...at[1], x: meta[0], y: meta[1], corre: alEspacio, dur: t, mira: o.x >= at[1].x ? 1 : -1 }
        }
        // el rival más cercano a la línea corre a cortar
        const df = Object.entries(g).filter(([k, v]) => k[0] === 'd' && v.vis)
          .sort((x, y) => dist([x[1].x, x[1].y], o.perdida) - dist([y[1].x, y[1].y], o.perdida))[0]
        if (df) {
          const objetivo: P = llega ? [df[1].x + (o.perdida[0] - df[1].x) * 0.6, df[1].y + (o.perdida[1] - df[1].y) * 0.6] : o.perdida
          nuevo[df[0]] = { ...df[1], x: objetivo[0], y: objetivo[1], corre: true, dur: t, mira: objetivo[0] >= df[1].x ? 1 : -1 }
        }
        return nuevo
      })
      setBalon({ x: fin[0], y: fin[1], dur: t, dueno: null, alto: esAlto ? Math.min(9, 2.5 + largo * 0.12) : 0, curva })
      await dormir(t + 120)
      setFigs((g) => Object.fromEntries(Object.entries(g).map(([k, v]) => [k, { ...v, corre: false }])))
      if (!llega) {
        setFigs((g) => Object.fromEntries(Object.entries(g).map(([k, v]) => [k, { ...v, triste: k[0] === 'a' }])))
        setCartel(quien === 'tu' ? '¡Te la cortaron!' : '¡Le cortaron el pase a la IA!')
        narrar(frases.cortada()); tribuna('murmullo')
        return 'perdida'
      }

      // siguiente foto REAL del mismo equipo con el balón cerca del receptor
      await dormir(250)
      s = await api.situacion(equipo, semillaBase * 100 + n * 10 + hechos + 1, [o.x, o.y], hechos + 1)
      portador = idReceptor || 'a0'
      setFigs((g) => {
        const nuevo = conArqueros({ ...g, ...asignar(g, 'a', [s.origen, ...s.companeros], [portador, 0]), ...asignar(g, 'd', s.rivales) }, s.rivales, s.origen)
        for (const k in nuevo) nuevo[k] = { ...nuevo[k], dur: 800, corre: g[k]?.vis && nuevo[k].vis && dist([g[k].x, g[k].y], [nuevo[k].x, nuevo[k].y]) > 0.5 }
        return nuevo
      })
      setBalon({ x: s.origen[0] + 1.3, y: s.origen[1], dur: 800, dueno: portador })
      setSit(s)
      await dormir(850)
      setFigs((g) => Object.fromEntries(Object.entries(g).map(([k, v]) => [k, { ...v, corre: false }])))
    }
  }, [mio, contra, semillaBase]) // eslint-disable-line react-hooks/exhaustive-deps

  const jugarPartido = useCallback(async () => {
    localStorage.setItem('fantasma.equipo', mio)
    setRegistro([]); setPenales([]); setStats({ decisiones: 0, comoModelo: 0 }); setFigs({}); setFase('jugando')
    silbato()
    let marcador = { tu: 0, modelo: 0 }
    for (let i = 0; i < ATAQUES * 2; i++) {
      const quien: Quien = i % 2 === 0 ? 'tu' : 'modelo'
      xgAtaque.current = 0
      setCartel(quien === 'tu' ? `Atacas tú · ${Math.floor(i / 2) + 1} de ${ATAQUES}` : `Ataca la IA · ${Math.floor(i / 2) + 1} de ${ATAQUES}`)
      await dormir(1100); setCartel(null)
      const final = await jugarAtaque(quien, i)
      if (!vivo.current) return
      setRegistro((r) => [...r, { quien, final, xg: xgAtaque.current }])
      if (final === 'gol') marcador = { ...marcador, [quien]: marcador[quien] + 1 }
      await dormir(1500); setCartel(null)
    }
    silbato(true)
    if (marcador.tu === marcador.modelo) {
      // empate: tanda de penales
      setCartel('¡Empate! Vamos a los penales'); narrar('¡Empate! Nos vamos a los penales.', true)
      await dormir(1800); setCartel(null)
      setFase('penales')
      const serie = await new Promise<Penal[]>((r) => { finPenales.current = r })
      setPenales(serie)
    }
    setFase('fin')
  }, [jugarAtaque, mio, nombre]) // eslint-disable-line react-hooks/exhaustive-deps

  // el balón: curva de Bézier (recta si no hay curva) y altura en parábola para los pases por arriba
  useEffect(() => {
    const desde = { ...bvRef.current }, t0 = performance.now(), dur = Math.max(1, balon.dur)
    const dx = balon.x - desde.x, dy = balon.y - desde.y, l = Math.hypot(dx, dy) || 1, c = balon.curva ?? 0
    const cx = (desde.x + balon.x) / 2 - (dy / l) * c * 2, cy = (desde.y + balon.y) / 2 + (dx / l) * c * 2
    let id = 0
    const paso = (ahora: number) => {
      const k = Math.min(1, (ahora - t0) / dur), e = balon.alto ? k : k * (2 - k), u = 1 - e
      const v = { x: u * u * desde.x + 2 * u * e * cx + e * e * balon.x, y: u * u * desde.y + 2 * u * e * cy + e * e * balon.y,
                  h: (balon.alto ?? 0) * 4 * e * u }
      bvRef.current = v; setBv(v)
      if (k < 1) id = requestAnimationFrame(paso)
    }
    id = requestAnimationFrame(paso)
    return () => cancelAnimationFrame(id)
  }, [balon])

  // la cámara sigue la jugada con un movimiento suave
  const objetivo = useMemo(() => encuadrar([
    ...Object.entries(figs).filter(([k, f]) => f.vis && k !== 'ka').map(([, f]) => [f.x, f.y] as P), [balon.x, balon.y]]),
  [figs, balon.x, balon.y])
  useEffect(() => {
    const desde = camaraRef.current, t0 = performance.now(), dur = 700
    let id = 0
    const paso = (t: number) => {
      const k = Math.min(1, (t - t0) / dur), e = k * (2 - k)
      const v = { x: desde.x + (objetivo.x - desde.x) * e, y: desde.y + (objetivo.y - desde.y) * e,
                  w: desde.w + (objetivo.w - desde.w) * e, h: desde.h + (objetivo.h - desde.h) * e }
      camaraRef.current = v; setCamara(v)
      if (k < 1) id = requestAnimationFrame(paso)
    }
    id = requestAnimationFrame(paso)
    return () => cancelAnimationFrame(id)
  }, [objetivo])

  // reloj para decidir
  useEffect(() => {
    if (!turno) return
    const t = setTimeout(() => decidir.current?.('tiempo'), SEGUNDOS * 1000)
    return () => clearTimeout(t)
  }, [turno])

  // historial de resultados guardado solo en este navegador
  useEffect(() => {
    if (fase !== 'fin') return
    const h = JSON.parse(localStorage.getItem('fantasma.historial') ?? '{"g":0,"e":0,"p":0}')
    h[ganador === 'tu' ? 'g' : ganador === null ? 'e' : 'p']++
    localStorage.setItem('fantasma.historial', JSON.stringify(h))
  }, [fase]) // eslint-disable-line react-hooks/exhaustive-deps

  const texto = useMemo(() => {
    const fila = (q: Quien) => registro.filter((r) => r.quien === q).map((r) => EMOJI[r.final]).join('')
    const fecha = new Date().toLocaleDateString('es', { day: '2-digit', month: '2-digit' })
    if (!registro.length && penales.length) {
      const serie = (q: Quien) => penales.filter((p) => p.quien === q).map((p) => (p.resultado === 'gol' ? '⚽' : '❌')).join('')
      return `El jugador fantasma · penales contra la IA\n${nombre(mio)} ${golesPenal('tu')} - ${golesPenal('modelo')} IA (${nombre(contra)})\n` +
        `Yo:  ${serie('tu')}\nIA:  ${serie('modelo')}\nLa IA aprende adónde pateas. ¿Le ganas? ${location.origin}`
    }
    return `El jugador fantasma${diario ? ` · reto del ${fecha}` : ''}\n` +
      `${nombre(mio)} ${goles('tu')} - ${goles('modelo')} IA (${nombre(contra)})` +
      (penales.length ? ` (penales ${golesPenal('tu')}-${golesPenal('modelo')})` : '') + '\n' +
      `Yo:  ${fila('tu')}\nIA:  ${fila('modelo')}\n` +
      `Decidí como la IA en ${stats.comoModelo} de ${stats.decisiones} jugadas\n¿Le ganas al modelo? ${location.origin}`
  }, [registro, diario, mio, contra, stats, penales]) // eslint-disable-line react-hooks/exhaustive-deps

  // ---------- pantallas ----------
  if (fase === 'menu') {
    const historial = JSON.parse(localStorage.getItem('fantasma.historial') ?? '{"g":0,"e":0,"p":0}')
    return (
      <div className="juego-menu">
        <h2>Tú contra la IA</h2>
        <p className="tenue">Juegas con jugadas reales: cada foto es una situación de un partido del Mundial 2022 o de una Eurocopa, con los jugadores donde estaban de verdad. Tú eliges a quién pasar o cuándo tirar. La IA juega con tu rival y decide con el mismo modelo que analiza los pases. Gana quien meta más goles en {ATAQUES} ataques; si empatan, hay penales. Los ataques empiezan en campo rival. También puedes tocar el césped para poner un pase al espacio.</p>
        <div className="juego-modos">
          <button className={diario ? 'activo' : ''} onClick={() => setDiario(true)}>Reto del día<i>mismas jugadas para todos hoy</i></button>
          <button className={!diario ? 'activo' : ''} onClick={() => setDiario(false)}>Partido libre<i>eliges al rival</i></button>
        </div>
        <div className="juego-equipos">
          <SelectorEquipo titulo="Tu selección" equipos={equipos} valor={mio} onCambio={setMio} />
          <span className="vs">vs</span>
          {diario
            ? <div className="selector-equipo fijo"><span className="tenue">La IA juega con</span><Muestra kit={UNIFORMES[contra]?.[0]} /><b>{nombre(contra)}</b></div>
            : <SelectorEquipo titulo="La IA juega con" equipos={equipos.filter((e) => e.original !== mio)} valor={contra} onCambio={setRival} />}
        </div>
        <div className="botones-jugar">
          <button className="boton-principal grande" disabled={!equipos.length} onClick={jugarPartido}>¡Jugar!</button>
          <button className="boton-secundario" disabled={!equipos.length || !datosPenales} onClick={() => {
            setRegistro([]); setPenales([]); setStats({ decisiones: 0, comoModelo: 0 }); setFigs({}); setSit(null)
            finPenales.current = (serie) => { setPenales(serie); setFase('fin') }
            setFase('penales')
          }}>Solo penales</button>
        </div>
        <p className="tenue pequeno">Tus resultados contra la IA: {historial.g} ganados · {historial.e} empatados · {historial.p} perdidos (solo en este navegador). Colores de uniforme aproximados.</p>
      </div>
    )
  }

  const quedan = PASES_MAXIMOS - pasesHechos
  const elegible = turno && ataca === 'tu'
  const visibles = Object.entries(figs).filter(([, f]) => f.vis || f.dur > 0)
  const orden = [...visibles].sort((x, y) => x[1].y - y[1].y)
  const kitDe = (id: string, f: Figura): Uniforme => {
    const atacaMio = ataca === 'tu'
    if (id === 'ka' || id === 'kd') return arqueros[(id === 'ka') === atacaMio ? 0 : 1]
    const deAtaque = id[0] === 'a'
    const esMio = deAtaque === atacaMio
    // arqueros: el defensor más cercano a su arco
    if (!deAtaque && dist([f.x, f.y], ARCO) < 9) return arqueros[esMio ? 0 : 1]
    if (deAtaque && dist([f.x, f.y], [0, A / 2]) < 12) return arqueros[esMio ? 0 : 1]
    return esMio ? kitMio : kitRival
  }
  // tocar el césped: pase al espacio (el modelo lo valora; experimental)
  const alEspacio = async (e: React.MouseEvent<SVGRectElement>) => {
    if (!elegible || quedan <= 0 || !sit || !svgRef.current) return
    const m = svgRef.current.getScreenCTM()
    if (!m) return
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse())
    const r = await api.valorarPunto(sit.id, p.x, p.y)
    if (!r.valido) { setAviso({ tono: 'mal', texto: r.motivo }); return }
    decidir.current?.({ espacio: r })
  }
  const puntoSvg = (e: React.PointerEvent): P | null => {
    const m = svgRef.current?.getScreenCTM()
    if (!m) return null
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse())
    return [p.x, p.y]
  }
  const moverDefensor = (e: React.PointerEvent) => {
    const id = arrastre.current
    if (!id || !defensa) return
    const p = puntoSvg(e), j = defensaRef.current.mapa[id]
    if (!p || j === undefined) return
    const o = defensaRef.current.orig[j], dd = dist(p, o), k = dd > MOVIMIENTO_DEFENSOR ? MOVIMIENTO_DEFENSOR / dd : 1
    const x = o[0] + (p[0] - o[0]) * k, y = o[1] + (p[1] - o[1]) * k
    setFigs((g) => ({ ...g, [id]: { ...g[id], x, y, dur: 0, corre: false } }))
  }
  const indiceDe = (f: Figura) => sit?.companeros.findIndex((c) => dist(c, [f.x, f.y]) < 0.3) ?? -1

  return (
    <div className="juego">
      <div className="juego-marcador">
        <div className={`lado ${ataca === 'tu' ? 'ataca' : ''}`}><Muestra kit={kitMio} /><span>{nombre(mio)} <i>(tú)</i></span><b>{goles('tu')}</b><small>xG {xg('tu').toFixed(2)}</small></div>
        <div className="medio">
          {registro.length < ATAQUES * 2 && fase === 'jugando'
            ? <>Ataque {Math.floor(registro.length / 2) + 1} de {ATAQUES}</>
            : 'Final'}
          <div className="emojis">
            <span>{registro.filter((r) => r.quien === 'tu').map((r, i) => <i key={i}>{EMOJI[r.final]}</i>)}</span>
            <span>{registro.filter((r) => r.quien === 'modelo').map((r, i) => <i key={i}>{EMOJI[r.final]}</i>)}</span>
          </div>
        </div>
        <div className={`lado derecha ${ataca === 'modelo' ? 'ataca' : ''}`}><small>xG {xg('modelo').toFixed(2)}</small><b>{goles('modelo')}</b><span>IA <i>({nombre(contra)})</i></span><Muestra kit={kitRival} /></div>
      </div>

      <div className="juego-cancha">
        <svg ref={svgRef} viewBox={`${camara.x} ${camara.y} ${camara.w} ${camara.h}`} className={`cesped ${elegible && quedan > 0 ? 'apuntando' : ''} ${defensa ? 'defendiendo' : ''}`} preserveAspectRatio="xMidYMid meet" role="img" aria-label="Cancha"
          onPointerMove={moverDefensor} onPointerUp={() => { arrastre.current = null }} onPointerLeave={() => { arrastre.current = null }}>
          <defs>
            <pattern id="franjas-cesped" width={21} height={68} patternUnits="userSpaceOnUse">
              <rect width={10.5} height={68} fill="#2f8f3e" /><rect x={10.5} width={10.5} height={68} fill="#2a8438" />
            </pattern>
            <pattern id="red" width={0.8} height={0.8} patternUnits="userSpaceOnUse">
              <path d="M 0 0 L 0.8 0.8 M 0.8 0 L 0 0.8" stroke="rgba(255,255,255,.55)" strokeWidth={0.06} />
            </pattern>
          </defs>
          <rect x={-6} y={-5} width={117} height={77} fill="#277a34" />
          <rect x={0} y={0} width={L} height={A} fill="url(#franjas-cesped)" onClick={alEspacio} />
          <g className="lineas-juego">
            <rect x={0} y={0} width={L} height={A} />
            <line x1={L / 2} y1={0} x2={L / 2} y2={A} />
            <circle cx={L / 2} cy={A / 2} r={9.15} />
            <rect x={0} y={A / 2 - 20.16} width={16.5} height={40.32} /><rect x={L - 16.5} y={A / 2 - 20.16} width={16.5} height={40.32} />
            <rect x={0} y={A / 2 - 9.16} width={5.5} height={18.32} /><rect x={L - 5.5} y={A / 2 - 9.16} width={5.5} height={18.32} />
          </g>
          <rect x={-2.2} y={A / 2 - 3.66} width={2.2} height={7.32} fill="url(#red)" className="arco" />
          <rect x={L} y={A / 2 - 3.66} width={2.2} height={7.32} fill="url(#red)" className="arco" />
          <text x={L - 1} y={-1.4} className="direccion">ataca hacia aquí →</text>
          {defensa && Object.values(defensaRef.current.mapa).map((j) => (
            <circle key={j} cx={defensaRef.current.orig[j][0]} cy={defensaRef.current.orig[j][1]} r={MOVIMIENTO_DEFENSOR} className="alcance-defensor" />
          ))}

          {orden.map(([id, f]) => {
            const k = id[0] === 'a' ? indiceDe(f) : -1
            const puede = elegible && id[0] === 'a' && k >= 0 && quedan > 0
            const movible = defensa && defensaRef.current.mapa[id] !== undefined
            return (
              <g key={id} className={`figura ${f.vis ? '' : 'oculta'} ${puede ? 'elegible' : ''} ${movible ? 'movible' : ''}`}
                style={{ transform: `translate(${f.x}px, ${f.y}px)`, transition: `transform ${f.dur}ms linear, opacity .4s` }}
                onClick={puede ? () => decidir.current?.(modoAlto ? { alto: k } : k) : undefined}
                onPointerDown={movible ? (e) => { arrastre.current = id; svgRef.current?.setPointerCapture(e.pointerId) } : undefined}
                onMouseEnter={puede ? () => setHover(k) : undefined} onMouseLeave={puede ? () => setHover(null) : undefined}>
                <g transform={`scale(${ESCALA})`}>
                {puede && <ellipse cx={0} cy={0} rx={1.9} ry={0.7} className="aro" />}
                <Munequito uniforme={kitDe(id, f)} semilla={id.charCodeAt(0) * 31 + Number(id.slice(1))} corre={f.corre}
                  mira={id[0] === 'd' ? -1 : f.mira} festeja={f.festeja} triste={f.triste} />
                {movible && <ellipse cx={0} cy={0} rx={1.9} ry={0.7} className="aro defensa" />}
                {puede && hover === k && sit && (
                  <g transform="translate(0 -5)" className="globo"><rect x={-5} y={-1.6} width={10} height={2.4} rx={1.2} /><text y={0.2}>llega {pct((modoAlto ? sit.altos : sit.opciones)[k].p_exito)}</text></g>
                )}
                </g>
              </g>
            )
          })}
          {bv.h > 0.2 && <ellipse cx={bv.x} cy={bv.y} rx={0.5 * ESCALA} ry={0.2 * ESCALA} fill="rgba(0,0,0,.35)" />}
          <g transform={`translate(${bv.x} ${bv.y - bv.h * 0.55}) scale(${ESCALA * (1 + bv.h * 0.03)}) translate(0 -0.45)`}><Balon /></g>
        </svg>

        {cartel && <div className={`cartel ${cartel.includes('GOO') ? 'gol' : ''}`}>{cartel}</div>}
        {fase === 'penales' && datosPenales && (
          <div className="capa-penales">
            <Penales datos={datosPenales} kitMio={kitMio} kitRival={kitRival} equipoMio={nombre(mio)} equipoRival={nombre(contra)}
              onFin={(serie) => finPenales.current?.(serie)} />
          </div>
        )}
        <button className="boton-sonido" onClick={() => setSonido(alternarSonido())} title="Narrador y sonidos">{sonido ? '🔊' : '🔇'}</button>
        {turno && <div className="reloj" key={`${sit?.id}-${pasesHechos}`}><i style={{ animationDuration: `${SEGUNDOS}s` }} /></div>}
        {defensa && <div className="reloj" key={`d-${sit?.id}-${pasesHechos}`}><i style={{ animationDuration: `${SEGUNDOS_DEFENSA}s` }} /></div>}
      </div>

      <div className="juego-acciones">
        {fase === 'jugando' && ataca === 'tu' && (
          <>
            <span className="tenue">{turno ? (quedan > 0 ? `Toca a un compañero, o el césped para un pase al espacio · te quedan ${quedan} pases` : 'Sin pases: ¡tira!') : ' '}</span>
            <div className="tipo-pase" role="group" aria-label="Tipo de pase">
              <button className={!modoAlto ? 'activo' : ''} onClick={() => setModoAlto(false)}>Raso</button>
              <button className={modoAlto ? 'activo' : ''} onClick={() => setModoAlto(true)}>Por arriba ⤴</button>
            </div>
            <button className="boton-tiro" disabled={!elegible || !sit || sit.tiro.xg === 0} onClick={() => decidir.current?.('tiro')}>
              {sit && sit.tiro.xg > 0 ? <>¡Tirar! <i>{pct(sit.tiro.xg)} de gol</i></> : 'Muy lejos para tirar'}
            </button>
          </>
        )}
        {fase === 'jugando' && ataca === 'modelo' && (defensa
          ? <><span className="tenue">¡Defiende! Arrastra a tus jugadores (hasta 5 m) para tapar un pase. La IA decide con tus posiciones.</span>
              <button className="boton-tiro" onClick={() => terminarDefensa.current?.()}>¡Listo!</button></>
          : <span className="tenue">La IA está decidiendo…</span>)}
        {aviso && <div className={`aviso ${aviso.tono}`}>{aviso.texto}</div>}
      </div>

      {fase === 'fin' && (
        <div className="juego-fin">
          <div className="tarjeta-fin">
            <h2>{ganador === 'tu' ? '¡Le ganaste a la IA!' : ganador === null ? 'Empate con la IA' : 'La IA te ganó'}</h2>
            {penales.length > 0 && <p className="tenue">Empate {goles('tu')}-{goles('modelo')}; en los penales, {golesPenal('tu')}-{golesPenal('modelo')}.</p>}
            <pre>{texto}</pre>
            <div className="botones-fin">
              <a className="boton-principal whatsapp" href={`https://wa.me/?text=${encodeURIComponent(texto)}`} target="_blank" rel="noreferrer">Compartir en WhatsApp</a>
              <button className="boton-secundario" onClick={() => { navigator.clipboard?.writeText(texto); setCopiado(true); setTimeout(() => setCopiado(false), 1500) }}>{copiado ? '¡Copiado!' : 'Copiar resultado'}</button>
              <button className="boton-secundario" onClick={() => { setFase('menu'); setSit(null) }}>Jugar otra vez</button>
            </div>
            <p className="tenue pequeno">Cada foto es real (StatsBomb 360). Lo que pasa después de tu decisión no es lo que pasó: el balón llega o no según la probabilidad del modelo, y la jugada sigue en otra foto real con el balón cerca de tu receptor.</p>
          </div>
        </div>
      )}
    </div>
  )
}

function Muestra({ kit }: { kit?: Uniforme }) {
  if (!kit) return null
  return (
    <svg viewBox="-1.2 -4.2 2.4 4.6" className="muestra-kit" aria-hidden>
      <Munequito uniforme={kit} semilla={7} />
    </svg>
  )
}

function SelectorEquipo({ titulo, equipos, valor, onCambio }: { titulo: string; equipos: EquipoJuego[]; valor: string; onCambio: (e: string) => void }) {
  return (
    <label className="selector-equipo">
      <span className="tenue">{titulo}</span>
      <Muestra kit={UNIFORMES[valor]?.[0]} />
      <select value={valor} onChange={(e) => onCambio(e.target.value)}>
        {equipos.map((e) => <option key={e.original} value={e.original}>{e.nombre}</option>)}
      </select>
    </label>
  )
}
