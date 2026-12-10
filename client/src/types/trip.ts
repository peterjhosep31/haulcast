// Shapes of POST /api/trips/plan/ (see the README). Times are ISO 8601 in UTC.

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

export interface Checkpoint {
  index: number
  mile: number
  lat: number
  lon: number
  eta: string
  level: RiskValue | null
  weather: Weather | null
  factors: { wind: RiskValue; rain: RiskValue; snow: RiskValue } | null
  load_rule_applied: boolean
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

export interface HeatmapCell {
  lat: number
  lon: number
  index: (number | null)[]
}

export interface Heatmap {
  start: string
  hours: number
  cells: HeatmapCell[]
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

export interface TripRequest {
  origin: string
  destination: string
  departure: string
  load_lb: number
  interval_mi: IntervalMi
}

/** Which checkpoint of which route is open on the map. */
export interface CheckpointRef {
  routeId: string
  index: number
}
