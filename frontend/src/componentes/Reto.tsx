import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { Cancha } from './Cancha'
import type { GrillaXT, Opcion, PaseDetalle } from '../tipos'

// Empate solo si la diferencia es despreciable (0,3 centésimas de gol). El fantasma usa un margen
// más estricto (0,01) porque ahí se acusa al jugador; aquí con 0,01 casi todo salía "igual".
const MARGEN = 0.003

type Resultado = 'mejor' | 'igual' | 'peor'

interface Respuesta {
  elegido: number
  valor: number
  puesto: number // 1 = la mejor opción según el modelo
  frente_al_jugador: Resultado
}

function comparar(a: number, b: number): Resultado {
  if (a > b + MARGEN) return 'mejor'
  if (a < b - MARGEN) return 'peor'
  return 'igual'
}

// el compañero que recibió (o al que iba) el pase real: el más cercano a su destino
function indiceDelReal(p: PaseDetalle): number {
  let mejor = -1, dist = Infinity
  p.companeros.forEach(([x, y], i) => {
    const d = Math.hypot(x - p.real.x, y - p.real.y)
    if (d < dist) { dist = d; mejor = i }
  })
  return dist < 1 ? mejor : -1
}

const pct = (o: Opcion) => `${Math.round(o.p_exito * 100)}%`
const val = (v: number) => `${v >= 0 ? '+' : ''}${(v * 100).toFixed(2)}`

export function Reto({ xt, equipo }: { xt: GrillaXT | null; equipo: string }) {
  const [semilla, setSemilla] = useState(() => Math.floor(Math.random() * 1e6))
  const [jugadas, setJugadas] = useState<PaseDetalle[]>([])
  const [i, setI] = useState(-1) // -1 = portada, jugadas.length = resumen
  const [respuestas, setRespuestas] = useState<Respuesta[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let vigente = true
    setJugadas([]); setRespuestas([]); setI(-1)
    api.reto(semilla)
      .then((lista) => Promise.all(lista.map((x) => api.pase(x.partido, x.id))))
      .then((d) => vigente && setJugadas(d))
      .catch((e) => setError(String(e)))
    return () => { vigente = false }
  }, [semilla])

  const pase = i >= 0 && i < jugadas.length ? jugadas[i] : null
  const respuesta = respuestas[i] ?? null

  const elegir = (k: number) => {
    if (!pase || respuesta) return
    const o = pase.opciones[k]
    const puesto = 1 + pase.opciones.filter((x) => x.valor > o.valor + 1e-9).length
    const r: Respuesta = { elegido: k, valor: o.valor, puesto, frente_al_jugador: comparar(o.valor, pase.real.valor) }
    setRespuestas((rs) => { const c = [...rs]; c[i] = r; return c })
  }

  const resumen = useMemo(() => {
    const n = respuestas.length
    const mejor = respuestas.filter((r) => r.frente_al_jugador === 'mejor').length
    const igual = respuestas.filter((r) => r.frente_al_jugador === 'igual').length
    const top = respuestas.filter((r) => r.puesto === 1).length
    const tuyo = respuestas.reduce((s, r) => s + r.valor, 0)
    const jugador = jugadas.slice(0, n).reduce((s, p) => s + p.real.valor, 0)
    const modelo = jugadas.slice(0, n).reduce((s, p) => s + Math.max(p.real.valor, ...p.opciones.map((o) => o.valor)), 0)
    return { n, mejor, igual, peor: n - mejor - igual, top, tuyo, jugador, modelo }
  }, [respuestas, jugadas])

  if (error) return <div className="error">{error}</div>

  if (i === -1) return (
    <div className="reto-portada">
      <h2>Tú decides</h2>
      <p>Diez jugadas reales de {equipo} en el Mundial 2022. Ves la foto del momento del pase, con los jugadores que veía la cámara. <b>Elige a quién se la pasas</b>, y después te mostramos qué hizo el jugador y qué opinaba el modelo.</p>
      <ul>
        <li>El modelo mide cada pase como <b>probabilidad de que llegue × amenaza que genera − riesgo si se pierde</b>.</li>
        <li>Es un juez imperfecto: no ve a los jugadores fuera de cámara, no sabe hacia dónde corrían ni qué pidió el entrenador.</li>
        <li>Hay jugadas donde el jugador decidió bien. No siempre la respuesta es "se equivocó".</li>
      </ul>
      <button className="boton-principal" disabled={jugadas.length === 0} onClick={() => setI(0)}>
        {jugadas.length ? 'Empezar' : 'Preparando jugadas…'}
      </button>
    </div>
  )

  if (!pase) {
    const { n, mejor, igual, peor, top, tuyo, jugador, modelo } = resumen
    const titular = mejor > peor ? `Decidiste mejor que ${equipo} en ${mejor} de ${n} jugadas`
      : mejor === peor ? `Empataste con ${equipo}: ${mejor} mejor, ${peor} peor`
      : `${equipo} decidió mejor que tú en ${peor} de ${n} jugadas`
    return (
      <div className="reto-portada">
        <h2>{titular}</h2>
        <div className="reto-cifras">
          <div><b>{mejor}</b><span>mejor que el jugador</span></div>
          <div><b>{igual}</b><span>igual</span></div>
          <div><b>{peor}</b><span>peor</span></div>
          <div><b>{top}</b><span>elegiste la mejor opción del modelo</span></div>
        </div>
        <p className="reto-valor">Valor total de tus pases <b>{val(tuyo)}</b> · de los jugadores <b>{val(jugador)}</b> · lo máximo según el modelo <b>{val(modelo)}</b></p>
        <p className="tenue">Valor en centésimas de gol esperado. Según el modelo, con lo que mostraba la foto; el jugador veía más que la cámara.</p>
        <button className="boton-principal" onClick={() => setSemilla(Math.floor(Math.random() * 1e6))}>Otras 10 jugadas</button>
      </div>
    )
  }

  const real = indiceDelReal(pase)
  const mejorValor = Math.max(...pase.opciones.map((o) => o.valor))
  const mensaje = !respuesta ? null
    : respuesta.puesto === 1 ? 'Elegiste la mejor opción según el modelo.'
    : respuesta.frente_al_jugador === 'mejor' ? `Mejor que ${pase.jugador}, aunque había una opción aún mejor.`
    : respuesta.frente_al_jugador === 'igual' ? `Prácticamente lo mismo que eligió ${pase.jugador}.`
    : `${pase.jugador} eligió mejor que tú.`

  return (
    <main className="reto">
      <section className="panel-cancha">
        <div className="reto-cabecera">
          <span className="tenue">Jugada {i + 1} de {jugadas.length} · {pase.periodo}.º tiempo · {pase.minuto}'</span>
          <h2>{pase.jugador} tiene el balón. ¿A quién se la pasas?</h2>
        </div>
        <Cancha pase={pase} xt={xt} control={null} capa="ninguna" espacio={null} paso={null}
          mostrarOpciones={false} acercar
          reto={{ elegido: respuesta?.elegido ?? null, onElegir: elegir }} />
      </section>

      <aside className="detalle reto-lado">
        {!respuesta ? (
          <p className="tenue">Haz clic en un compañero (amarillo) para pasarle el balón. La zona rayada no la veía la cámara: ahí puede haber jugadores.</p>
        ) : (
          <>
            <div className={`veredicto ${respuesta.frente_al_jugador === 'peor' ? '' : 'con-fantasma'}`}>
              <b>{mensaje}</b>
              <span>Tu opción fue la {respuesta.puesto}.ª de {pase.opciones.length} según el modelo.</span>
            </div>
            <div className="reto-comparacion">
              <div className="reto-fila tuyo"><span>Tu pase</span><b>{val(respuesta.valor)}</b><i>llega el {pct(pase.opciones[respuesta.elegido])}</i></div>
              <div className="reto-fila real"><span>{pase.jugador} {real === respuesta.elegido ? '(igual que tú)' : ''}</span><b>{val(pase.real.valor)}</b><i>llega el {pct(pase.real)}</i></div>
              <div className="reto-fila fantasma"><span>Mejor opción del modelo</span><b>{val(Math.max(mejorValor, pase.real.valor))}</b><i>{pase.fantasma ? `llega el ${pct(pase.fantasma)}` : 'la que eligió el jugador'}</i></div>
            </div>
            <p className="tenue">Blanco: lo que hizo el jugador. Cian: el fantasma. Morado: tu pase. La ✕ marca dónde se perdería el balón.</p>
            <button className="boton-principal" onClick={() => setI(i + 1)}>
              {i + 1 < jugadas.length ? 'Siguiente jugada' : 'Ver resultado'}
            </button>
          </>
        )}
      </aside>
    </main>
  )
}
