import type { Pins, PlaceField, PlaceSuggestion } from '../types/trip'

// Where the routing service covers: the same box the server checks (North America, from Puerto
// Rico and Hawaii to the Arctic coast). A click outside it is refused before asking the server.
const MIN_LAT = 14
const MAX_LAT = 75
const MIN_LON = -180
const MAX_LON = -50

export function inServiceArea(lat: number, lon: number): boolean {
  return lat >= MIN_LAT && lat <= MAX_LAT && lon >= MIN_LON && lon <= MAX_LON
}

/** A point with no town name (the server could not name it): shown as its coordinates. */
export function coordinateLabel(lat: number, lon: number): string {
  return `${lat.toFixed(3)}, ${lon.toFixed(3)}`
}

/** The place at a point, named by its coordinates. */
export function placeAtPoint(lat: number, lon: number): PlaceSuggestion {
  return { label: coordinateLabel(lat, lon), lat, lon }
}

/** The places the form has picked, as the points the map marks. */
export function pinsOf(picked: Record<PlaceField, PlaceSuggestion | null>): Pins {
  const pin = (place: PlaceSuggestion | null): Pins[PlaceField] => (place ? [place.lon, place.lat] : null)
  return { origin: pin(picked.origin), destination: pin(picked.destination) }
}
