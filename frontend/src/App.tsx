import { useEffect, useMemo, useState } from 'react'
import { api } from './api'
import { Cancha } from './componentes/Cancha'
import { Detalle } from './componentes/Detalle'
import { LineaTiempo, marcadorEn } from './componentes/LineaTiempo'
import { ListaPases } from './componentes/ListaPases'
import { Posesion } from './componentes/Posesion'
import { Ranking } from './componentes/Ranking'
import { Juego } from './juego/Juego'
import { Reto } from './componentes/Reto'
import { TablaJugadores } from './componentes/TablaJugadores'
import type { Capa, Espacio, FilaJugador, Gol, GrillaXT, MapaControl, PasoPosesion, Info, PaseDetalle, PaseResumen, Partido } from './tipos'

type Orden = 'ganancia' | 'minuto'
type Vista = 'jugadas' | 'jugadores' | 'reto' | 'ranking' | 'juego'

export default function App() {
  const [info, setInfo] = useState<Info | null>(null)
  const [xt, setXt] = useState<GrillaXT | null>(null)
  const [partidos, setPartidos] = useState<Partido[]>([])
  const [partido, setPartido] = useState<number | null>(null)
  const [pases, setPases] = useState<PaseResumen[]>([])
  const [jugadores, setJugadores] = useState<FilaJugador[]>([])
  const [goles, setGoles] = useState<Gol[]>([])
  const [seleccionado, setSeleccionado] = useState<string | null>(null)
  const [detalle, setDetalle] = useState<PaseDetalle | null>(null)
  const [soloFantasmas, setSoloFantasmas] = useState(true)
  const [jugador, setJugador] = useState('')
  const [orden, setOrden] = useState<Orden>('ganancia')
  const [vista, setVista] = useState<Vista>('juego')
  const [capa, setCapa] = useState<Capa>('control')
  const [control, setControl] = useState<MapaControl | null>(null)
  const [espacio, setEspacio] = useState<Espacio | null>(null)
  const [pasos, setPasos] = useState<PasoPosesion[]>([])
  const [paso, setPaso] = useState<number | null>(null) // null = el pase analizado
  const [mostrarOpciones, setMostrarOpciones] = useState(true)
  const [acercar, setAcercar] = useState(true)
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([api.info(), api.xt(), api.partidos()])
      .then(([i, x, ps]) => { setInfo(i); setXt(x); setPartidos(ps); setPartido(ps[0]?.id ?? null) })
      .catch(() => setError('No se pudo conectar con el backend. ¿Está corriendo uvicorn en el puerto 8000?'))
  }, [])

  useEffect(() => {
    if (partido === null) return
    setCargando(true)
    setSeleccionado(null)
    setDetalle(null)
    Promise.all([api.pases(partido), api.jugadores(partido), api.goles(partido)])
      .then(([ps, js, gs]) => { setPases(ps); setJugadores(js); setGoles(gs) })
      .catch((e) => setError(String(e)))
      .finally(() => setCargando(false))
  }, [partido])

  const visibles = useMemo(() => {
    const f = pases.filter((p) => (!soloFantasmas || p.valor_fantasma !== null) && (!jugador || p.jugador === jugador))
    return orden === 'ganancia'
      ? [...f].sort((a, b) => b.ganancia - a.ganancia)
      : [...f].sort((a, b) => a.periodo - b.periodo || a.minuto - b.minuto || a.segundo - b.segundo)
  }, [pases, soloFantasmas, jugador, orden])

  // al cambiar de partido o de filtros, abre la primera jugada de la lista
  useEffect(() => {
    if (visibles.length && !visibles.some((p) => p.id === seleccionado)) setSeleccionado(visibles[0].id)
  }, [visibles, seleccionado])

  useEffect(() => {
    if (partido === null || !seleccionado) return
    let vigente = true
    api.pase(partido, seleccionado).then((d) => vigente && setDetalle(d)).catch((e) => setError(String(e)))
    return () => { vigente = false }
  }, [partido, seleccionado])

  // pase al espacio y posesión: se piden aparte para no frenar la carga del pase
  useEffect(() => {
    setEspacio(null); setPasos([]); setPaso(null)
    if (partido === null || !seleccionado) return
    let vigente = true
    api.espacio(partido, seleccionado).then((e) => vigente && setEspacio(e)).catch(() => {})
    api.posesion(partido, seleccionado).then((p) => vigente && setPasos(p)).catch(() => {})
    return () => { vigente = false }
  }, [partido, seleccionado])

  // ← / → recorren la posesión
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if (vista !== 'jugadas' || !['ArrowLeft', 'ArrowRight'].includes(e.key) || pasos.length < 2) return
      if ((e.target as HTMLElement).tagName === 'SELECT') return
      e.preventDefault()
      const base = paso ?? pasos.findIndex((p) => p.es_el_pase)
      const j = Math.max(0, Math.min(pasos.length - 1, base + (e.key === 'ArrowRight' ? 1 : -1)))
      setPaso(pasos[j].es_el_pase ? null : j)
    }
    window.addEventListener('keydown', tecla)
    return () => window.removeEventListener('keydown', tecla)
  }, [pasos, paso, vista])

  // el mapa de control solo se pide si la capa está activa
  useEffect(() => {
    setControl(null)
    if (partido === null || !seleccionado || capa !== 'control') return
    let vigente = true
    api.control(partido, seleccionado).then((m) => vigente && setControl(m)).catch(() => {})
    return () => { vigente = false }
  }, [partido, seleccionado, capa])

  // ↑ / ↓ recorren la lista
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if (vista !== 'jugadas' || !['ArrowUp', 'ArrowDown'].includes(e.key)) return
      if ((e.target as HTMLElement).tagName === 'SELECT') return
      e.preventDefault()
      const i = visibles.findIndex((p) => p.id === seleccionado)
      const j = Math.max(0, Math.min(visibles.length - 1, i + (e.key === 'ArrowDown' ? 1 : -1)))
      if (visibles[j]) setSeleccionado(visibles[j].id)
    }
    window.addEventListener('keydown', tecla)
    return () => window.removeEventListener('keydown', tecla)
  }, [visibles, seleccionado, vista])

  const nombresJugadores = useMemo(() => [...new Set(pases.map((p) => p.jugador))].sort(), [pases])
  const conFantasma = pases.filter((p) => p.valor_fantasma !== null).length
  const actual = partidos.find((p) => p.id === partido) ?? null
  const marcador = useMemo(() => {
    if (!detalle || !actual) return null
    const m = marcadorEn(goles, detalle, actual.local)
    return `${actual.local} ${m.local}-${m.visitante} ${actual.visitante}`
  }, [detalle, actual, goles])

  // clic en la línea de tiempo: si la jugada no está en la lista filtrada, se quita el filtro
  const elegirDesdeTiempo = (id: string) => {
    if (!visibles.some((p) => p.id === id)) { setSoloFantasmas(false); setJugador('') }
    setSeleccionado(id)
  }

  if (error) return <div className="error">{error}</div>

  return (
    <div className="app">
      <header>
        <button className="marca" onClick={() => setVista('juego')} title="Ir al juego">
          <span className="logo" aria-hidden />
          <div>
            <h1>El jugador fantasma</h1>
            <p>La mejor opción que no se eligió</p>
          </div>
        </button>

        <div className="cabecera-derecha">
          {info && (
            <div className="metricas" title="Calidad del modelo de pase, medida con partidos que no vio al entrenar">
              <span><b>{info.metricas.partidos_entrenamiento}</b> partidos de entrenamiento</span>
              <span>AUC Ecuador <b>{info.metricas.auc_ecuador.toFixed(2)}</b></span>
              <span title={`Entrenado ${info.version.entrenado}. Cada número de la app sale de esta versión.`}>modelo <b className="version">{info.version.id}</b></span>
            </div>
          )}
        </div>
      </header>

      {vista !== 'juego' && (
        <div className="barra-seccion">
          <button className="volver" onClick={() => setVista('juego')}>← Volver al juego</button>
          <b>{({ jugadas: 'Análisis de partidos', jugadores: 'Análisis de partidos', ranking: 'Ranking del Mundial', reto: 'Tú decides' } as Record<string, string>)[vista]}</b>
          {(vista === 'jugadas' || vista === 'jugadores') && (
            <>
              <nav className="partidos" aria-label="Partidos">
                {partidos.map((p) => (
                  <button key={p.id} className={p.id === partido ? 'activo' : ''} onClick={() => setPartido(p.id)}>
                    <span>{p.local}</span>
                    <b>{p.goles_local}<i>-</i>{p.goles_visitante}</b>
                    <span>{p.visitante}</span>
                  </button>
                ))}
              </nav>
              <div className="pestanas">
                <button className={vista === 'jugadas' ? 'activo' : ''} onClick={() => setVista('jugadas')}>Jugadas</button>
                <button className={vista === 'jugadores' ? 'activo' : ''} onClick={() => setVista('jugadores')}>Jugadores</button>
              </div>
            </>
          )}
        </div>
      )}

      {vista === 'juego' ? (
        <Juego />
      ) : vista === 'ranking' ? (
        <Ranking equipo={info?.equipo ?? 'Ecuador'} />
      ) : vista === 'reto' ? (
        <Reto xt={xt} equipo={info?.equipo ?? 'Ecuador'} />
      ) : vista === 'jugadores' ? (
        <TablaJugadores filas={jugadores} />
      ) : (
        <>
          <section className="franja">
            <div className="franja-titulo">
              <span>Mundial 2022 · pases de Ecuador</span>
              <span className="tenue"><i className="muestra-barra" /> barra cian = había una opción mejor (más alta, más valor perdido) · <i className="muestra-gol" /> gol</span>
            </div>
            <LineaTiempo pases={pases} goles={goles} equipo={info?.equipo ?? 'Ecuador'}
              seleccionado={seleccionado} onSeleccionar={elegirDesdeTiempo} />
          </section>

          <main>
            <section className="panel-lista">
              <div className="filtros">
                <label className="interruptor">
                  <input type="checkbox" checked={soloFantasmas} onChange={(e) => setSoloFantasmas(e.target.checked)} />
                  Solo con fantasma ({conFantasma} de {pases.length})
                </label>
                <select value={jugador} onChange={(e) => setJugador(e.target.value)} aria-label="Jugador">
                  <option value="">Todos los jugadores</option>
                  {nombresJugadores.map((n) => <option key={n}>{n}</option>)}
                </select>
                <select value={orden} onChange={(e) => setOrden(e.target.value as Orden)} aria-label="Orden">
                  <option value="ganancia">Más valor perdido primero</option>
                  <option value="minuto">Por minuto</option>
                </select>
              </div>
              {cargando ? <p className="vacio">Analizando el partido…</p> : (
                <ListaPases pases={visibles} seleccionado={seleccionado} onSeleccionar={setSeleccionado} />
              )}
            </section>

            <section className="panel-cancha">
              <Cancha pase={detalle} xt={xt} control={control} capa={capa} espacio={espacio}
                paso={paso !== null ? pasos[paso] ?? null : null} mostrarOpciones={mostrarOpciones} acercar={acercar} />
              <Posesion pasos={pasos} indice={paso} onIndice={setPaso} />
              <div className="controles">
                <label className="interruptor">
                  <input type="checkbox" checked={acercar} onChange={(e) => setAcercar(e.target.checked)} />
                  Acercar a la jugada
                </label>
                <label className="interruptor">
                  <input type="checkbox" checked={mostrarOpciones} onChange={(e) => setMostrarOpciones(e.target.checked)} />
                  Todas las opciones
                </label>
                <div className="selector-capa" role="radiogroup" aria-label="Capa de la cancha">
                  {([['ninguna', 'Sin capa'], ['control', 'Zonas de influencia'], ['xt', 'Amenaza (xT)']] as [Capa, string][]).map(([k, txt]) => (
                    <button key={k} role="radio" aria-checked={capa === k} className={capa === k ? 'activo' : ''} onClick={() => setCapa(k)}>{txt}</button>
                  ))}
                </div>
                <span className="tenue atajo">↑ ↓ cambiar de jugada · ← → recorrer la posesión</span>
              </div>
            </section>

            <Detalle pase={detalle} marcador={marcador} espacio={espacio} />
          </main>
        </>
      )}

      <footer>Datos: StatsBomb Open Data · las posiciones son fotos por evento, no tracking continuo</footer>
    </div>
  )
}
