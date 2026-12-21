import { useState } from 'react'
import type { Capa, Espacio, GrillaXT, MapaControl, Opcion, PaseDetalle, PasoPosesion, Punto } from '../tipos'

// Cancha en metros: 105 x 68, el equipo con el balón ataca hacia la derecha (x = 105).
// El backend ya convierte las coordenadas de StatsBomb; aquí todo está en metros.
const L = 105
const A = 68
const MEDIO = A / 2

interface Props {
  pase: PaseDetalle | null
  xt: GrillaXT | null
  control: MapaControl | null
  capa: Capa
  espacio: Espacio | null
  paso: PasoPosesion | null // si no es null, se muestra ese momento de la posesión en vez del pase
  mostrarOpciones: boolean
  acercar: boolean
  // modo "Tú decides": mientras elegido es null, se oculta la respuesta y los compañeros se pueden elegir
  reto?: { elegido: number | null; onElegir: (i: number) => void }
}

const VISTA_COMPLETA = { x: -4, y: -4, w: 113, h: 76 }

// Encuadre que contiene a todos los jugadores visibles y el pase, con la proporción de la cancha.
function encuadre(puntos: Punto[]) {
  if (!puntos.length) return VISTA_COMPLETA
  const xs = puntos.map((p) => p[0])
  const ys = puntos.map((p) => p[1])
  let x0 = Math.max(-4, Math.min(...xs) - 10)
  let x1 = Math.min(L + 4, Math.max(...xs) + 10)
  let y0 = Math.max(-4, Math.min(...ys) - 10)
  let y1 = Math.min(A + 4, Math.max(...ys) + 10)
  const prop = VISTA_COMPLETA.w / VISTA_COMPLETA.h
  if ((x1 - x0) / (y1 - y0) < prop) {
    const w = (y1 - y0) * prop
    const c = (x0 + x1) / 2
    x0 = c - w / 2
    x1 = c + w / 2
  } else {
    const h = (x1 - x0) / prop
    const c = (y0 + y1) / 2
    y0 = c - h / 2
    y1 = c + h / 2
  }
  // si casi es la cancha entera, mejor mostrarla completa
  if (x1 - x0 > 92) return VISTA_COMPLETA
  return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 }
}

// Medidas reglamentarias (metros)
const AREA = { fondo: 16.5, ancho: 40.32 }
const AREA_CHICA = { fondo: 5.5, ancho: 18.32 }
const ARCO = 7.32
const PENAL = 11
const CIRCULO = 9.15

function Lineas() {
  return (
    <g className="lineas">
      <rect x={0} y={0} width={L} height={A} />
      <line x1={L / 2} y1={0} x2={L / 2} y2={A} />
      <circle cx={L / 2} cy={MEDIO} r={CIRCULO} />
      <circle cx={L / 2} cy={MEDIO} r={0.35} className="punto" />
      {[0, 1].map((lado) => {
        const x = (v: number) => (lado === 0 ? v : L - v)
        const izq = (ancho: number) => (lado === 0 ? 0 : L - ancho)
        // arco del área: parte del círculo de 9,15 m alrededor del penal que queda fuera del área
        const dx = AREA.fondo - PENAL
        const dy = Math.sqrt(CIRCULO ** 2 - dx ** 2)
        const arco = lado === 0
          ? `M ${AREA.fondo} ${MEDIO - dy} A ${CIRCULO} ${CIRCULO} 0 0 1 ${AREA.fondo} ${MEDIO + dy}`
          : `M ${L - AREA.fondo} ${MEDIO - dy} A ${CIRCULO} ${CIRCULO} 0 0 0 ${L - AREA.fondo} ${MEDIO + dy}`
        return (
          <g key={lado}>
            <rect x={izq(AREA.fondo)} y={MEDIO - AREA.ancho / 2} width={AREA.fondo} height={AREA.ancho} />
            <rect x={izq(AREA_CHICA.fondo)} y={MEDIO - AREA_CHICA.ancho / 2} width={AREA_CHICA.fondo} height={AREA_CHICA.ancho} />
            <rect x={lado === 0 ? -1.8 : L} y={MEDIO - ARCO / 2} width={1.8} height={ARCO} className="arco" />
            <circle cx={x(PENAL)} cy={MEDIO} r={0.35} className="punto" />
            <path d={arco} />
          </g>
        )
      })}
    </g>
  )
}

function MapaXT({ xt }: { xt: GrillaXT }) {
  const max = Math.max(...xt.grilla.flat())
  const w = L / xt.columnas
  const h = A / xt.filas
  return (
    <g>
      {xt.grilla.map((col, i) =>
        col.map((v, j) => (
          <rect key={`${i}-${j}`} x={i * w} y={j * h} width={w} height={h}
            fill="#00e5ff" opacity={0.04 + 0.5 * Math.sqrt(v / max)} />
        )),
      )}
    </g>
  )
}

type P = [number, number]

// Curva solo para los pases que StatsBomb marca como altos; la altura real no se conoce,
// así que la curva es ilustrativa (indica "por alto", no la trayectoria exacta).
function trazo(desde: P, hasta: P, curvo: boolean) {
  if (!curvo) return `M ${desde[0]} ${desde[1]} L ${hasta[0]} ${hasta[1]}`
  const [dx, dy] = [hasta[0] - desde[0], hasta[1] - desde[1]]
  const k = 0.18
  const cx = (desde[0] + hasta[0]) / 2 - dy * k
  const cy = (desde[1] + hasta[1]) / 2 + dx * k
  return `M ${desde[0]} ${desde[1]} Q ${cx} ${cy} ${hasta[0]} ${hasta[1]}`
}

// Zonas de influencia: amarillo = Ecuador llegaría primero, rojo = el rival. Más intenso, más seguro.
function MapaDeControl({ m }: { m: MapaControl }) {
  return (
    <g className="mapa-control">
      {m.grilla.map((col, i) =>
        col.map((v, j) => v === null ? null : (
          <rect key={`${i}-${j}`} x={i * m.paso} y={j * m.paso} width={m.paso + 0.05} height={m.paso + 0.05}
            fill={v >= 0.5 ? '#ffd100' : '#ff3b5c'} opacity={0.42 * Math.abs(v - 0.5) * 2} />
        )),
      )}
    </g>
  )
}

function Flecha({ desde, hasta, clase, curvo = false }: { desde: P; hasta: P; clase: string; curvo?: boolean }) {
  return <path d={trazo(desde, hasta, curvo)} className={`flecha ${clase}`} markerEnd={`url(#punta-${clase})`} />
}

function FueraDeCamara({ id, area }: { id: string; area: Punto[] }) {
  if (area.length < 3) return null
  return (
    <>
      <mask id={id}>
        <rect x={-4} y={-4} width={L + 8} height={A + 8} fill="white" />
        <polygon points={area.map((p) => p.join(',')).join(' ')} fill="black" />
      </mask>
      {/* lo que no veía la cámara: rayado, porque ahí puede haber jugadores que no conocemos */}
      <rect x={-4} y={-4} width={L + 8} height={A + 8} fill="url(#rayado)" mask={`url(#${id})`} />
    </>
  )
}

// Un momento de la posesión (una foto por evento, no un video).
function Momento({ paso }: { paso: PasoPosesion }) {
  const color = paso.propio ? 'con-balon' : 'rival-balon'
  const etiqueta = `${paso.tipo}${paso.jugador ? ` · ${paso.jugador}` : ''}${paso.xg !== null ? ` · xG ${paso.xg.toFixed(2)}` : ''}`
  return (
    <g>
      <FueraDeCamara id="fuera-momento" area={paso.area_visible} />
      {paso.fin && (paso.tipo === 'Conducción'
        ? <line x1={paso.origen[0]} y1={paso.origen[1]} x2={paso.fin[0]} y2={paso.fin[1]} className="conduccion" />
        : <Flecha desde={paso.origen} hasta={paso.fin} clase={paso.propio ? 'real' : 'rival'} />)}
      {paso.rival.map(([x, y], i) => <circle key={`r${i}`} cx={x} cy={y} r={1.5} className="rival" />)}
      {paso.ecuador.map(([x, y], i) => <circle key={`e${i}`} cx={x} cy={y} r={1.5} className="companero" />)}
      <circle cx={paso.origen[0]} cy={paso.origen[1]} r={2} className={color} />
      <text x={Math.min(Math.max(paso.origen[0], 14), L - 14)} y={paso.origen[1] > 6 ? paso.origen[1] - 3.4 : paso.origen[1] + 5.5} className="nombre">{etiqueta}</text>
      {!paso.foto && <text x={L / 2} y={4} className="aviso-cancha">Este evento no tiene foto 360: solo se sabe dónde ocurrió</text>}
    </g>
  )
}

export function Cancha({ pase, xt, control, capa, espacio, paso, mostrarOpciones, acercar, reto }: Props) {
  const oculto = reto !== undefined && reto.elegido === null
  const [hover, setHover] = useState<Opcion | null>(null)
  const puntos: Punto[] = paso
    ? [...paso.ecuador, ...paso.rival, paso.origen, ...(paso.fin ? [paso.fin] : [])]
    : pase && reto ? [...pase.companeros, ...pase.rivales, pase.origen] // en el reto, sin el destino real: no dar pistas
    : pase ? [...pase.companeros, ...pase.rivales, pase.origen, pase.fin_real, ...(espacio ? [[espacio.x, espacio.y] as Punto] : [])] : []
  const v = acercar && puntos.length ? encuadre(puntos) : VISTA_COMPLETA
  const maxValor = pase ? Math.max(...pase.opciones.map((o) => o.valor), pase.real.valor, 1e-6) : 1
  const opacidad = (o: Opcion) => 0.1 + 0.65 * Math.max(0, o.valor / maxValor)

  return (
    <div className="cancha-caja">
      <svg viewBox={`${v.x} ${v.y} ${v.w} ${v.h}`} className="cancha" role="img" aria-label="Cancha con la jugada">
        <defs>
          {[['real', '#ffffff'], ['fantasma', '#00e5ff'], ['espacio', '#4ade80'], ['rival', '#ff3b5c'], ['tuyo', '#c084fc']].map(([id, color]) => (
            <marker key={id} id={`punta-${id}`} viewBox="0 0 10 10" refX="8" refY="5"
              markerWidth="4" markerHeight="4" orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" fill={color} />
            </marker>
          ))}
          <pattern id="rayado" width="2.2" height="2.2" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <line x1="0" y1="0" x2="0" y2="2.2" className="raya" />
          </pattern>
        </defs>
        <rect x={-4} y={-4} width={L + 8} height={A + 8} className="cesped" />
        {capa === 'xt' && xt && <MapaXT xt={xt} />}
        {capa === 'control' && control && !paso && <MapaDeControl m={control} />}
        <Lineas />

        {paso && <Momento paso={paso} />}

        {pase && !paso && (
          <g>
            <FueraDeCamara id="fuera-pase" area={pase.area_visible} />

            {mostrarOpciones && !oculto && pase.opciones.map((o, i) => (
              <line key={i} x1={pase.origen[0]} y1={pase.origen[1]} x2={o.x} y2={o.y}
                className="opcion" style={{ opacity: opacidad(o) }} />
            ))}

            {!oculto && <>
            {/* pase real: hasta donde llegó el balón (dato); si se cortó, punteado hasta el destinatario estimado */}
            <Flecha desde={pase.origen} hasta={pase.fin_real} clase="real" curvo={pase.altura === 'alto'} />
            {pase.destino === 'estimado' && (
              <g className="estimado">
                <line x1={pase.fin_real[0]} y1={pase.fin_real[1]} x2={pase.real.x} y2={pase.real.y} />
                <circle cx={pase.real.x} cy={pase.real.y} r={2.6} />
                <text x={pase.real.x} y={pase.real.y + 5.2}>¿a él?</text>
              </g>
            )}
            {pase.destino === 'receptor' && <circle cx={pase.real.x} cy={pase.real.y} r={2.4} className="receptor" />}
            {pase.fantasma && (
              <>
                <Flecha desde={pase.origen} hasta={[pase.fantasma.x, pase.fantasma.y]} clase="fantasma" />
                <circle cx={pase.fantasma.x} cy={pase.fantasma.y} r={3} className="anillo-fantasma" />
              </>
            )}
            {espacio && (
              <g className="espacio">
                <Flecha desde={pase.origen} hasta={[espacio.x, espacio.y]} clase="espacio" />
                <rect x={espacio.x - 1.6} y={espacio.y - 1.6} width={3.2} height={3.2} transform={`rotate(45 ${espacio.x} ${espacio.y})`} />
              </g>
            )}

            {[pase.real, pase.fantasma].filter((o): o is Opcion => o !== null).map((o, i) => (
              <g key={`p${i}`} className={`perdida ${i === 0 ? 'de-real' : 'de-fantasma'}`}
                transform={`translate(${o.perdida[0]} ${o.perdida[1]})`}>
                <line x1={-1} y1={-1} x2={1} y2={1} /><line x1={-1} y1={1} x2={1} y2={-1} />
              </g>
            ))}
            </>}
            {reto && reto.elegido !== null && pase.companeros[reto.elegido] && (
              <Flecha desde={pase.origen} hasta={pase.companeros[reto.elegido]} clase="tuyo" />
            )}
            {pase.rivales.map(([x, y], i) => <circle key={`r${i}`} cx={x} cy={y} r={1.5} className="rival" />)}
            {pase.companeros.map(([x, y], i) => {
              const o = pase.opciones[i]
              return (
                <circle key={`c${i}`} cx={x} cy={y} r={oculto ? 1.8 : 1.5}
                  className={`companero ${oculto ? 'elegible' : ''} ${reto?.elegido === i ? 'elegido' : ''}`}
                  onClick={oculto ? () => reto.onElegir(i) : undefined}
                  onMouseEnter={() => !oculto && setHover(o)} onMouseLeave={() => setHover(null)}>
                  {oculto && <title>Pasársela a este compañero</title>}
                </circle>
              )
            })}
            <circle cx={pase.origen[0]} cy={pase.origen[1]} r={2} className="con-balon" />
            <text x={Math.min(Math.max(pase.origen[0], 8), L - 8)} y={pase.origen[1] > 6 ? pase.origen[1] - 3.4 : pase.origen[1] + 5.5} className="nombre">{pase.jugador}</text>

            {hover && (
              <g transform={`translate(${Math.min(hover.x + 2.5, L - 31)} ${Math.max(hover.y - 9, 0)})`} className="tooltip">
                <rect width={30} height={15.5} rx={1} />
                <text x={1.5} y={3.4}>Llega: {(hover.p_exito * 100).toFixed(0)}%  ·  si llega: +{(hover.ataque * 100).toFixed(2)}</text>
                <text x={1.5} y={6.9}>Si se pierde: −{(hover.riesgo * 100).toFixed(2)}</text>
                <text x={1.5} y={10.4}>Espacio propio: {(hover.control * 100).toFixed(0)}%</text>
                <text x={1.5} y={13.9}>Valor neto: {(hover.valor * 100).toFixed(2)}</text>
              </g>
            )}
          </g>
        )}
      </svg>
      {oculto ? (
        <div className="leyenda">
          <span><i className="punto-ecu" /> Ecuador: haz clic en uno para pasársela</span>
          <span><i className="punto-rival" /> Rival</span>
          <span><i className="muestra-rayado" /> Fuera de cámara (puede haber jugadores)</span>
        </div>
      ) : (
      <div className="leyenda">
        {reto && <span><i className="linea-tuyo" /> Tu pase</span>}
        <span><i className="punto-ecu" /> Ecuador</span>
        <span><i className="punto-rival" /> Rival</span>
        <span><i className="linea-real" /> Pase real</span>
        {!paso && <>
          <span><i className="linea-fantasma" /> Fantasma</span>
          {espacio && <span><i className="linea-espacio" /> Al espacio (experimental)</span>}
          <span><i className="linea-estimada" /> Destino estimado</span>
          <span><b className="equis">✕</b> Dónde se perdería (estimado)</span>
        </>}
        {paso && <span><i className="linea-conduccion" /> Conducción</span>}
        <span><i className="muestra-rayado" /> Fuera de cámara</span>
        {capa === 'control' && !paso && <span><i className="muestra-control" /> Zona de Ecuador / del rival</span>}
        {!paso && <span className="tenue">Curva = pase por alto · pasa el mouse sobre un compañero</span>}
      </div>
      )}
    </div>
  )
}
