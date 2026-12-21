import type { DatosPenales, EquipoJuego, SituacionJuego, ValorPunto } from './juego/tipos'
import type { Espacio, FilaJugador, Gol, MapaControl, PasoPosesion, GrillaXT, Info, PaseDetalle, PaseResumen, Partido, Ranking } from './tipos'

async function pedir<T>(ruta: string): Promise<T> {
  const r = await fetch(`/api${ruta}`)
  if (!r.ok) throw new Error(`${r.status} en ${ruta}`)
  return r.json() as Promise<T>
}

export const api = {
  info: () => pedir<Info>('/info'),
  partidos: () => pedir<Partido[]>('/partidos'),
  pases: (partido: number) => pedir<PaseResumen[]>(`/partidos/${partido}/pases`),
  pase: (partido: number, id: string) => pedir<PaseDetalle>(`/partidos/${partido}/pases/${id}`),
  jugadores: (partido: number) => pedir<FilaJugador[]>(`/partidos/${partido}/jugadores`),
  control: (partido: number, id: string) => pedir<MapaControl>(`/partidos/${partido}/pases/${id}/control`),
  espacio: (partido: number, id: string) => pedir<Espacio | null>(`/partidos/${partido}/pases/${id}/espacio`),
  juegoEquipos: () => pedir<EquipoJuego[]>('/juego/equipos'),
  situacion: (equipo: string, semilla: number, cerca?: [number, number], pases = 0) =>
    pedir<SituacionJuego>(`/juego/situacion?equipo=${encodeURIComponent(equipo)}&semilla=${semilla}&pases=${pases}` +
      (cerca ? `&x=${cerca[0]}&y=${cerca[1]}` : '')),
  valorarPunto: (id: string, x: number, y: number) => pedir<ValorPunto>(`/juego/valorar?id=${id}&x=${x.toFixed(2)}&y=${y.toFixed(2)}`),
  defender: async (id: string, rivales: [number, number][], pases = 0) => {
    const r = await fetch('/api/juego/defender', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, rivales, pases }) })
    if (!r.ok) throw new Error(`Error ${r.status}`)
    return (await r.json()) as SituacionJuego
  },
  penales: () => pedir<DatosPenales>('/juego/penales'),
  ranking: () => pedir<Ranking>('/ranking'),
  reto: (semilla: number) => pedir<{ partido: number; id: string }[]>(`/reto?semilla=${semilla}`),
  posesion: (partido: number, id: string) => pedir<PasoPosesion[]>(`/partidos/${partido}/pases/${id}/posesion`),
  goles: (partido: number) => pedir<Gol[]>(`/partidos/${partido}/goles`),
  xt: () => pedir<GrillaXT>('/xt'),
}
