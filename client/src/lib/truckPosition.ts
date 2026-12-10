import type { LngLat, RestStop, Route } from '../types/trip'
import { pointAlong } from './geo'

export type TruckStatus = 'before' | 'driving' | 'resting' | 'arrived'

export interface TruckState {
  status: TruckStatus
  mile: number
  totalMiles: number
  position: LngLat
  /** The rest the truck is taking, when it is resting. */
  rest?: RestStop
}

/**
 * Where the truck is at an instant, from the checkpoints' ETAs: its mile is
 * interpolated between two checkpoints, then placed on the route's line, so it
 * follows the road even when checkpoints are 50 miles apart.
 *
 * The ETAs include the route's rests. The truck stands still during a rest, and
 * between checkpoints it moves on the clock of the driving alone (the time with
 * the rests already taken left out), so a rest between two checkpoints does not
 * slow it down on the way.
 */
export function truckAt(route: Route, atMs: number): TruckState | null {
  const checkpoints = route.checkpoints
  const line = route.geometry
  if (checkpoints.length < 2 || line.length === 0) return null

  // Checkpoint miles are measured along the route's points; the route's own distance is the
  // one shown on its card, so the truck reports miles on that scale.
  const lineMiles = checkpoints[checkpoints.length - 1].mile
  const scale = lineMiles > 0 && route.distance_mi > 0 ? route.distance_mi / lineMiles : 1
  const totalMiles = lineMiles * scale

  const rests = route.rests.map((rest) => ({ rest, start: Date.parse(rest.start), end: Date.parse(rest.end) }))
  const resting = rests.find(({ start, end }) => start <= atMs && atMs < end)
  if (resting) {
    const mile = resting.rest.mile * scale
    return { status: 'resting', mile, totalMiles, position: [resting.rest.lon, resting.rest.lat], rest: resting.rest }
  }
  // Time on the road: the rests already over are taken out.
  const driven = (ms: number) => ms - rests.reduce((sum, { start, end }) => (end <= ms ? sum + (end - start) : sum), 0)

  const times = checkpoints.map((checkpoint) => driven(Date.parse(checkpoint.eta)))
  const now = driven(atMs)
  const last = times.length - 1

  if (now <= times[0]) return { status: 'before', mile: 0, totalMiles, position: line[0] }
  if (now >= times[last]) {
    return { status: 'arrived', mile: totalMiles, totalMiles, position: line[line.length - 1] }
  }

  const next = times.findIndex((time) => time > now)
  const from = next - 1
  const span = times[next] - times[from]
  const share = span > 0 ? (now - times[from]) / span : 0
  const lineMile = checkpoints[from].mile + (checkpoints[next].mile - checkpoints[from].mile) * share
  return {
    status: 'driving',
    mile: lineMile * scale,
    totalMiles,
    position: pointAlong(line, lineMiles > 0 ? lineMile / lineMiles : 0),
  }
}
