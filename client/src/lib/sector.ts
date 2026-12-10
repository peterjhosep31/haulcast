import type { Checkpoint, LngLat, Route } from '../types/trip'
import { haversineMi } from './geo'

const alongCache = new WeakMap<LngLat[], number[]>()

/** The distance from the start of the line to each of its points. */
function distancesAlong(line: LngLat[]): number[] {
  let found = alongCache.get(line)
  if (!found) {
    found = [0]
    for (let i = 1; i < line.length; i++) found.push(found[i - 1] + haversineMi(line[i - 1], line[i]))
    alongCache.set(line, found)
  }
  return found
}

/**
 * The mile of the route's line closest to a point of the map, on the scale of the
 * checkpoints' miles. The point is projected onto the line's segments, not just its
 * vertices: on a straight road the line has points many miles apart.
 */
export function lineMileNear(route: Route, point: LngLat): number {
  const line = route.geometry
  const lineMiles = route.checkpoints[route.checkpoints.length - 1]?.mile ?? 0
  if (line.length < 2 || lineMiles <= 0) return 0

  // A flat projection, centred on the point: good for the few miles that matter here.
  const k = Math.cos((point[1] * Math.PI) / 180)
  let nearest = Infinity
  let segment = 0
  let share = 0
  for (let i = 0; i < line.length - 1; i++) {
    const ax = (line[i][0] - point[0]) * k
    const ay = line[i][1] - point[1]
    const bx = (line[i + 1][0] - point[0]) * k
    const by = line[i + 1][1] - point[1]
    const dx = bx - ax
    const dy = by - ay
    const length = dx * dx + dy * dy
    const t = length === 0 ? 0 : Math.min(1, Math.max(0, -(ax * dx + ay * dy) / length))
    const distance = (ax + dx * t) ** 2 + (ay + dy * t) ** 2
    if (distance < nearest) {
      nearest = distance
      segment = i
      share = t
    }
  }

  const along = distancesAlong(line)
  const total = along[along.length - 1]
  if (total <= 0) return 0
  const mile = along[segment] + (along[segment + 1] - along[segment]) * share
  return (mile / total) * lineMiles
}

/** The checkpoint closest to a mile: the one that speaks for the sector around it. */
export function checkpointAtMile(route: Route, lineMile: number): Checkpoint | null {
  let nearest: Checkpoint | null = null
  let distance = Infinity
  for (const checkpoint of route.checkpoints) {
    const gap = Math.abs(checkpoint.mile - lineMile)
    if (gap < distance) {
      nearest = checkpoint
      distance = gap
    }
  }
  return nearest
}

/** The checkpoint whose sector of the route holds a point of the map. */
export function checkpointNear(route: Route, point: LngLat): Checkpoint | null {
  return checkpointAtMile(route, lineMileNear(route, point))
}
