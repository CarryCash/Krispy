import type { Destino, Espacio, Explicacion, Opcion, PaseDetalle } from '../tipos'

function pct(v: number) {
  return `${(v * 100).toFixed(0)}%`
}

// "68% (±6)": la mitad del ancho del rango (ver tipos.ts)
function conRango(o: Opcion) {
  if (!o.p_rango) return pct(o.p_exito)
  const mas = Math.max(1, Math.round(((o.p_rango[1] - o.p_rango[0]) / 2) * 100))
  return `${pct(o.p_exito)} (±${mas})`
}

function num(v: number) {
  return `${v > 0 ? '+' : ''}${(v * 100).toFixed(2)}`
}

// Una columna de la comparación: valor neto grande, y de dónde sale.
function Columna({ titulo, o, max, clase, nota }: { titulo: string; o: Opcion; max: number; clase: string; nota?: string }) {
  const ancho = (v: number) => `${Math.max(0, (v / max) * 100)}%`
  return (
    <div className={`columna ${clase}`}>
      <span className="col-titulo">{titulo}{nota && <em> {nota}</em>}</span>
      <b className={`col-valor ${o.valor < 0 ? 'negativo' : ''}`}>{num(o.valor)}</b>
      <span className="col-llega" title={o.p_rango ? `Entre ${pct(o.p_rango[0])} y ${pct(o.p_rango[1])}: lo que se equivoca el modelo en este rango en un torneo que no vio, y lo que cambia al reentrenarlo con otros partidos` : undefined}>
        llega el {conRango(o)}
      </span>
      <span className="col-llega">espacio {pct(o.control)} propio</span>
      <div className="barra-fondo" title="Verde: lo que se gana si llega · rojo: lo que se arriesga si se pierde">
        <div className={`barra-relleno ${clase}`} style={{ width: ancho(o.ataque) }} />
        <div className="barra-relleno riesgo" style={{ width: ancho(o.riesgo) }} />
      </div>
      <small><span className="ataque-txt">{num(o.ataque)}</span> si llega</small>
      <small><span className="riesgo-txt">−{(o.riesgo * 100).toFixed(2)}</span> si se pierde</small>
    </div>
  )
}

function Razones({ items }: { items: Explicacion[] }) {
  const orden = [...items].sort((a, b) => Math.abs(b.efecto) - Math.abs(a.efecto)).slice(0, 3)
  return (
    <ul className="razones">
      {orden.map((e) => (
        <li key={e.variable}>
          <span className={e.efecto >= 0 ? 'sube' : 'baja'}>{e.efecto >= 0 ? '▲' : '▼'}</span>
          {e.texto}: <b>{e.valor}</b>
        </li>
      ))}
    </ul>
  )
}

const TEXTO_DESTINO: Record<Destino, [string, string]> = {
  receptor: ['real', 'Receptor visible en la foto del momento del pase'],
  punto_final: ['real', 'Destino: donde terminó el balón (no había compañero cerca en la foto)'],
  estimado: ['estimado', 'Destinatario estimado por la dirección del pase (el pase se cortó)'],
}

// Qué es dato medido y qué es estimación del modelo, para no presentar hipótesis como hechos.
function Procedencia({ pase }: { pase: PaseDetalle }) {
  const [tipo, texto] = TEXTO_DESTINO[pase.destino]
  const filas: [string, string][] = [
    ['real', `Posiciones de ${pase.companeros.length} compañeros y ${pase.rivales.length} rivales: foto 360 de StatsBomb`],
    [tipo, texto],
    ['estimado', 'Probabilidad de que llegue: modelo calibrado con partidos que no vio; el ± es su error típico en ese rango en un torneo que no vio'],
    ['estimado', 'Zonas de influencia: todos parten quietos (la foto no da velocidades) y solo cuentan los jugadores visibles'],
    ['estimado', '✕ Dónde se perdería: estimación geométrica (frente al rival más cercano a la línea)'],
    ['falta', 'Zona rayada: fuera de cámara, puede haber jugadores que no se ven'],
  ]
  return (
    <ul className="procedencia">
      {filas.map(([t, txt]) => (
        <li key={txt}><span className={`etiqueta ${t}`}>{t === 'falta' ? 'sin datos' : t}</span>{txt}</li>
      ))}
    </ul>
  )
}

interface Props {
  pase: PaseDetalle | null
  marcador: string | null
  espacio: Espacio | null
}

// Confianza del veredicto: en qué fracción de los modelos remuestreados se mantiene.
function Confianza({ c }: { c: string | null }) {
  if (c === null) return null
  return (
    <span className={`confianza ${c}`} title="Se movió cada probabilidad en contra de este veredicto, en todo su ±. Alta: el veredicto aguanta. Media: solo aguanta la mitad. Baja: no aguanta. No incluye lo que la cámara no ve.">
      Confianza {c}
    </span>
  )
}

export function Detalle({ pase, marcador, espacio }: Props) {
  if (!pase) return <aside className="detalle"><p className="vacio">Elige una jugada.</p></aside>
  const f = pase.fantasma
  // el pase al espacio solo se muestra si vale claramente más que el real y que el fantasma
  const e = espacio && espacio.valor - Math.max(pase.real.valor, f?.valor ?? -1) >= 0.01 ? espacio : null
  const max = Math.max(pase.real.ataque, pase.real.riesgo, f?.ataque ?? 0, f?.riesgo ?? 0, e?.ataque ?? 0, e?.riesgo ?? 0, 1e-6)
  const veces = f && pase.real.valor > 0 ? f.valor / pase.real.valor : null

  return (
    <aside className="detalle">
      <p className="contexto">
        {pase.periodo === 1 ? '1.er' : '2.º'} tiempo · {pase.minuto}:{String(pase.segundo).padStart(2, '0')}
        {marcador && <> · <b>{marcador}</b></>}
      </p>
      <h2>{pase.jugador}</h2>
      <p className="sub">
        {pase.completo ? `Pase completo a ${pase.receptor ?? '¿?'}` : 'Pase fallido'}
        {pase.altura === 'alto' && ' · por alto'}
      </p>

      {f ? (
        <div className="veredicto fantasma">
          <span className="veredicto-icono" aria-hidden>◌</span>
          <div>
            <b>Había una opción mejor{f.alto ? ' (por arriba)' : ''}</b> <Confianza c={pase.confianza} />
            <p>
              {pase.real.valor < 0
                ? 'El pase real arriesgaba más de lo que ganaba: si se perdía, el rival quedaba con peligro.'
                : veces && veces < 50 ? `El fantasma valía ${veces.toFixed(1)} veces más.` : 'El pase real casi no generaba peligro.'}
            </p>
          </div>
        </div>
      ) : (
        <div className="veredicto bien">
          <span className="veredicto-icono" aria-hidden>✓</span>
          <div><b>Buena decisión</b> <Confianza c={pase.confianza} /><p>Ninguna otra opción visible valía claramente más.</p></div>
        </div>
      )}

      <div className="comparacion">
        <Columna titulo="Pase real" o={pase.real} max={max} clase="real" />
        {f && <Columna titulo="Fantasma" o={f} max={max} clase="fantasma" />}
        {e && <Columna titulo="Al espacio" nota="experimental" o={e} max={max} clase="espacio" />}
      </div>
      {e && <p className="nota">◆ <b>Al espacio</b>: un punto libre donde Ecuador llegaría primero, no los pies de un compañero. Es experimental: el modelo aprendió sobre todo de pases al pie, y no sabemos si el compañero habría leído la jugada.</p>}

      <h3>Por qué</h3>
      <div className="porque">
        {f?.explicacion && <div><p className="mini">Fantasma</p><Razones items={f.explicacion} /></div>}
        {pase.real.explicacion && <div><p className="mini">Pase real</p><Razones items={pase.real.explicacion} /></div>}
      </div>
      <p className="nota">▲ ayuda a que el pase llegue · ▼ lo hace más difícil. Valor = lo que se gana si llega − lo que se arriesga si se pierde (en centésimas de gol esperado). Distancias en metros.</p>

      <h3>Qué es dato y qué es estimación</h3>
      <Procedencia pase={pase} />
    </aside>
  )
}
