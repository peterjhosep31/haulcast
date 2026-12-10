// Shapes of the trip API (see the README): /api/trips/preview/, /plan/ and /heatmap/.
// Times are ISO 8601 in UTC.

export type RiskValue = 0 | 1 | 2 | 3 | 4
export type LevelKey = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'
export type LngLat = [lng: number, lat: number]
export type IntervalMi = 10 | 25 | 50

export interface Place {
  name: string
  lat: number
  lon: number
}

export interface Weather {
  wind_mph: number
  rain_in_hr: number
  snow_in_hr: number
}

/** The weather at a place and time, with the risk level of each condition and of the worst. */
export interface Conditions {
  level: RiskValue | null
  weather: Weather | null
  factors: { wind: RiskValue; rain: RiskValue; snow: RiskValue } | null
  load_rule_applied: boolean
}

/** A place along a route, with the weather for the hour the truck gets there. */
export interface Checkpoint extends Conditions {
  index: number
  mile: number
  lat: number
  lon: number
  eta: string
}

export interface RouteSummary {
  miles_by_level: Record<LevelKey, number>
  unknown_mi: number
  average_risk: number | null
  max_level: RiskValue | null
  has_no_travel: boolean
}

export interface Route {
  id: string
  forced: boolean
  distance_mi: number
  duration_s: number
  arrival: string
  geometry: LngLat[]
  summary: RouteSummary
  checkpoints: Checkpoint[]
}

export interface Recommendation {
  route_id: string | null
  criterion: string
  reason: string
  ranking: string[]
  excluded: string[]
}

/** Where the heatmap has a point. The plan lists them; their values arrive in chunks. */
export interface HeatmapPosition {
  lat: number
  lon: number
}

/** One value per hour from the heatmap's start; null where there is no forecast. */
type PerHour<T> = (T | null)[]

export interface HeatmapCell extends HeatmapPosition {
  /** Risk index 0-1: what the colours are drawn from. */
  index: PerHour<number>
  /** The weather behind the index, in the units of Checkpoint.weather. */
  wind_mph: PerHour<number>
  rain_in_hr: PerHour<number>
  snow_in_hr: PerHour<number>
  wind_level: PerHour<RiskValue>
  rain_level: PerHour<RiskValue>
  snow_level: PerHour<RiskValue>
  /** Whether the wind level was raised by the rules for a heavy load. */
  load_rule: boolean[]
}

export interface Heatmap {
  start: string
  hours: number
  /** Miles between points along the routes: the circles are sized from it. */
  spacing_mi: number
  /** The recommended route's points first. */
  cells: HeatmapPosition[]
}

/** One chunk of POST /api/trips/heatmap/. */
export interface HeatmapChunk {
  start: string
  hours: number
  cells: HeatmapCell[]
}

/** The first route of a trip, from POST /api/trips/preview/, shown while the plan is worked out. */
export interface TripPreview {
  origin: Place
  destination: Place
  departure: string
  route: {
    id: string
    distance_mi: number
    duration_s: number
    arrival: string
    geometry: LngLat[]
  }
}

export interface TripPlan {
  origin: Place
  destination: Place
  departure: string
  load_lb: number
  gross_weight_lb: number
  overweight: boolean
  max_legal_load_lb: number
  interval_mi: IntervalMi
  routes: Route[]
  recommendation: Recommendation
  heatmap: Heatmap
}

/** A city offered while the user types, with the point the trip will use for it. */
export interface PlaceSuggestion {
  label: string
  lat: number
  lon: number
}

export interface TripRequest {
  origin: string
  destination: string
  /** [lat, lon] of a place picked from the suggestions: the server does not look it up again. */
  origin_point?: [number, number]
  destination_point?: [number, number]
  departure: string
  load_lb: number
  interval_mi: IntervalMi
}

/** Which checkpoint of which route is open on the map. */
export interface CheckpointRef {
  routeId: string
  index: number
}
