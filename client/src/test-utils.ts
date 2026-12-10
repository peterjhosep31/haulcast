import type { Checkpoint, HeatmapCell, HeatmapPosition, LevelKey, LngLat, RestStop, Route, RiskValue, TripPlan } from './types/trip'

export function makeCheckpoint(overrides: Partial<Checkpoint> = {}): Checkpoint {
  return {
    index: 0,
    mile: 0,
    lat: 41,
    lon: -105,
    eta: '2026-12-10T14:00:00Z',
    level: 0,
    weather: { wind_mph: 5, gust_mph: 8, rain_in_hr: 0, snow_in_hr: 0 },
    factors: { wind: 0, rain: 0, snow: 0 },
    load_rule_applied: false,
    ...overrides,
  }
}

export function makeRoute(
  id: string,
  overrides: {
    duration_s?: number
    miles?: Partial<Record<LevelKey, number>>
    geometry?: LngLat[]
    checkpoints?: Checkpoint[]
    required_rest_s?: number
    rests?: RestStop[]
  } = {},
): Route {
  const miles = { low: 100, moderate: 0, high: 0, severe: 0, no_travel: 0, ...overrides.miles }
  return {
    id,
    forced: false,
    distance_mi: Object.values(miles).reduce((a, b) => a + b, 0),
    duration_s: overrides.duration_s ?? 36_000,
    driving_s: (overrides.duration_s ?? 36_000) - (overrides.rests ?? []).reduce((sum, r) => sum + (Date.parse(r.end) - Date.parse(r.start)) / 1000, 0),
    required_rest_s: overrides.required_rest_s ?? 0,
    rests: overrides.rests ?? [],
    arrival: '2026-12-10T22:00:00Z',
    geometry: overrides.geometry ?? [[-105, 41], [-104, 40]],
    summary: {
      miles_by_level: miles,
      unknown_mi: 0,
      average_risk: 0,
      max_level: 0 as RiskValue,
      has_no_travel: miles.no_travel > 0,
    },
    checkpoints: overrides.checkpoints ?? [makeCheckpoint()],
  }
}

/** A heatmap cell with the given risk index per hour, and calm weather behind every hour that has one. */
export function makeHeatmapCell(lat: number, lon: number, index: (number | null)[]): HeatmapCell {
  const calm = <T>(value: T) => index.map((v) => (v === null ? null : value))
  return {
    lat,
    lon,
    index,
    wind_mph: calm(5),
    gust_mph: calm(8),
    rain_in_hr: calm(0),
    snow_in_hr: calm(0),
    wind_level: calm(0 as RiskValue),
    rain_level: calm(0 as RiskValue),
    snow_level: calm(0 as RiskValue),
    load_rule: index.map(() => false),
  }
}

export const START = '2026-12-10T08:00:00Z'

/** A plan whose heatmap starts at 08:00 UTC, with the given departure and routes. */
export function makePlan(
  overrides: { departure?: string; routes?: Route[]; cells?: HeatmapPosition[]; hours?: number; spacing_mi?: number } = {},
): TripPlan {
  const routes = overrides.routes ?? [makeRoute('A')]
  return {
    origin: { name: 'Cheyenne, WY', lat: 41.14, lon: -104.82 },
    destination: { name: 'Salt Lake City, UT', lat: 40.76, lon: -111.89 },
    departure: overrides.departure ?? '2026-12-10T10:00:00Z',
    load_lb: 42_000,
    gross_weight_lb: 77_000,
    overweight: false,
    max_legal_load_lb: 45_000,
    interval_mi: 25,
    include_rests: false,
    include_gusts: false,
    routes,
    recommendation: { route_id: routes[0]?.id ?? null, criterion: 'duration', reason: '', ranking: [], excluded: [] },
    heatmap: {
      start: START,
      hours: overrides.hours ?? 49,
      spacing_mi: overrides.spacing_mi ?? 12.5,
      cells: overrides.cells ?? [{ lat: 41, lon: -105 }],
    },
  }
}
