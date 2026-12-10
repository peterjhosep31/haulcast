import type { LngLat, Route } from '../types/trip'
import { pointAlong } from './geo'

export type TruckStatus = 'before' | 'driving' | 'arrived'

export interface TruckState {
  status: TruckStatus
  mile: number
  /** The same mile on the scale of the checkpoints' miles: what finds the checkpoint it is at. */
  lineMile: number
  totalMiles: number
  position: LngLat
}

/**
 * Where the truck is at an instant, from the checkpoints' ETAs: its mile is
 * interpolated between two checkpoints, then placed on the route's line, so it
 * follows the road even when checkpoints are 50 miles apart.
 */
export function truckAt(route: Route, atMs: number): TruckState | null {
  const checkpoints = route.checkpoints
  const line = route.geometry
  if (checkpoints.length < 2 || line.length === 0) return null

  const times = checkpoints.map((checkpoint) => Date.parse(checkpoint.eta))
  // Checkpoint miles are measured along the route's points; the route's own distance is the
  // one shown on its card, so the truck reports miles on that scale.
  const lineMiles = checkpoints[checkpoints.length - 1].mile
  const scale = lineMiles > 0 && route.distance_mi > 0 ? route.distance_mi / lineMiles : 1
  const totalMiles = lineMiles * scale
  const last = times.length - 1

  if (atMs <= times[0]) return { status: 'before', mile: 0, lineMile: 0, totalMiles, position: line[0] }
  if (atMs >= times[last]) {
    return { status: 'arrived', mile: totalMiles, lineMile: lineMiles, totalMiles, position: line[line.length - 1] }
  }

  const next = times.findIndex((time) => time > atMs)
  const from = next - 1
  const span = times[next] - times[from]
  const share = span > 0 ? (atMs - times[from]) / span : 0
  const lineMile = checkpoints[from].mile + (checkpoints[next].mile - checkpoints[from].mile) * share
  return {
    status: 'driving',
    mile: lineMile * scale,
    lineMile,
    totalMiles,
    position: pointAlong(line, lineMiles > 0 ? lineMile / lineMiles : 0),
  }
}
