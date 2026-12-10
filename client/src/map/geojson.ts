import { isNearLine } from '../lib/heatFocus'
import type { HeatmapCell, LngLat, Route, TripPreview } from '../types/trip'

// Minimal GeoJSON types, so the app does not depend on @types/geojson.
export type Collection<G, P> = {
  type: 'FeatureCollection'
  features: { type: 'Feature'; geometry: G; properties: P }[]
}
export type LineGeometry = { type: 'LineString'; coordinates: LngLat[] }
export type PointGeometry = { type: 'Point'; coordinates: LngLat }

export type RouteProps = { id: string }
/** `level` is the risk level 0-4, or -1 when there is no forecast. */
export type CheckpointProps = { routeId: string; index: number; level: number }

export function routesGeoJson(routes: Route[]): Collection<LineGeometry, RouteProps> {
  return {
    type: 'FeatureCollection',
    features: routes.map((route) => ({
      type: 'Feature',
      geometry: { type: 'LineString', coordinates: route.geometry },
      properties: { id: route.id },
    })),
  }
}

/** The preview route, drawn alone while the plan is worked out. */
export function previewGeoJson(preview: TripPreview): Collection<LineGeometry, RouteProps> {
  return {
    type: 'FeatureCollection',
    features: [
      {
        type: 'Feature',
        geometry: { type: 'LineString', coordinates: preview.route.geometry },
        properties: { id: preview.route.id },
      },
    ],
  }
}

export function checkpointsGeoJson(routes: Route[]): Collection<PointGeometry, CheckpointProps> {
  return {
    type: 'FeatureCollection',
    features: routes.flatMap((route) =>
      route.checkpoints.map((checkpoint) => ({
        type: 'Feature' as const,
        geometry: { type: 'Point' as const, coordinates: [checkpoint.lon, checkpoint.lat] as LngLat },
        properties: { routeId: route.id, index: checkpoint.index, level: checkpoint.level ?? -1 },
      })),
    ),
  }
}

export type Bounds = [sw: LngLat, ne: LngLat]

/** The box holding every route, or null when there is nothing to show. */
export function routesBounds(routes: Route[]): Bounds | null {
  return linesBounds(routes.map((route) => route.geometry))
}

/** The box holding every point of the lines, or null when there are none. */
export function linesBounds(lines: LngLat[][]): Bounds | null {
  let west = Infinity
  let south = Infinity
  let east = -Infinity
  let north = -Infinity
  for (const line of lines) {
    for (const [lng, lat] of line) {
      west = Math.min(west, lng)
      east = Math.max(east, lng)
      south = Math.min(south, lat)
      north = Math.max(north, lat)
    }
  }
  return Number.isFinite(west) ? [[west, south], [east, north]] : null
}

/**
 * Where to put each route's tag. A tag goes on the point of its route that is farthest from the
 * other routes' roads (so tags do not sit where the routes share a road) and, among those, farthest
 * from the tags already placed (so routes that run together do not pile their tags on one spot).
 */
export function routeTagPositions(routes: Route[]): Record<string, LngLat> {
  const positions: Record<string, LngLat> = {}
  const placed: LngLat[] = []
  for (const route of routes) {
    const geometry = route.geometry
    if (geometry.length === 0) continue
    const others = routes.filter((other) => other.id !== route.id).flatMap((other) => other.geometry)
    const from = Math.floor(geometry.length * 0.1)
    const to = Math.max(from + 1, Math.ceil(geometry.length * 0.9))
    const stride = Math.max(1, Math.floor((to - from) / MAX_TAG_CANDIDATES))

    let best = geometry[Math.floor(geometry.length / 2)]
    let bestScore = -1
    let bestApart = -1
    for (let i = from; i < to; i += stride) {
      const point = geometry[i]
      const fromRoads = others.length === 0 ? Infinity : nearestDistanceSq(point, others)
      const fromTags = placed.length === 0 ? Infinity : nearestDistanceSq(point, placed)
      const score = Math.min(fromRoads, fromTags)
      // The farthest from the roads and the tags; on a tie, the one farthest from the tags.
      if (score > bestScore || (score === bestScore && fromTags > bestApart)) {
        best = point
        bestScore = score
        bestApart = fromTags
      }
    }
    positions[route.id] = best
    placed.push(best)
  }
  return positions
}

const MAX_TAG_CANDIDATES = 400

function nearestDistanceSq(point: LngLat, points: LngLat[]): number {
  const scale = Math.cos((point[1] * Math.PI) / 180)
  let nearest = Infinity
  for (const other of points) {
    const dx = (other[0] - point[0]) * scale
    const dy = other[1] - point[1]
    nearest = Math.min(nearest, dx * dx + dy * dy)
  }
  return nearest
}

/** The name of the property telling whether a heatmap point lies on a route: `near_A`, `near_B`... */
export const nearProperty = (routeId: string) => `near_${routeId}`

/**
 * The heatmap as points with one property per hour: `h0` ... `h48`. Hours with no forecast are left out.
 * When the routes' sampled lines are given, each point also says (1 or 0) whether it lies within `nearMi`
 * of each route, so the map can fade the weather of the routes that are not selected.
 */
export function heatmapGeoJson(
  cells: HeatmapCell[],
  routeLines: Record<string, LngLat[]> = {},
  nearMi = 0,
): Collection<PointGeometry, Record<string, number>> {
  const ids = Object.keys(routeLines)
  return {
    type: 'FeatureCollection',
    features: cells.map((cell) => {
      const point: LngLat = [cell.lon, cell.lat]
      return {
        type: 'Feature' as const,
        geometry: { type: 'Point' as const, coordinates: point },
        properties: {
          ...Object.fromEntries(cell.index.flatMap((value, hour) => (value === null ? [] : [[`h${hour}`, value] as const]))),
          ...Object.fromEntries(ids.map((id) => [nearProperty(id), isNearLine(point, routeLines[id], nearMi) ? 1 : 0])),
        },
      }
    }),
  }
}

/** The average latitude of the heatmap points, to size its circles in miles. */
export function heatmapLatitude(cells: { lat: number }[]): number {
  if (cells.length === 0) return 39
  return cells.reduce((sum, cell) => sum + cell.lat, 0) / cells.length
}
