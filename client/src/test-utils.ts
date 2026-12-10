import type { Checkpoint, LevelKey, LngLat, Route, RiskValue } from './types/trip'

export function makeCheckpoint(overrides: Partial<Checkpoint> = {}): Checkpoint {
  return {
    index: 0,
    mile: 0,
    lat: 41,
    lon: -105,
    eta: '2026-12-10T14:00:00Z',
    level: 0,
    weather: { wind_mph: 5, rain_in_hr: 0, snow_in_hr: 0 },
    factors: { wind: 0, rain: 0, snow: 0 },
    load_rule_applied: false,
    ...overrides,
  }
}

export function makeRoute(
  id: string,
  overrides: { duration_s?: number; miles?: Partial<Record<LevelKey, number>>; geometry?: LngLat[]; checkpoints?: Checkpoint[] } = {},
): Route {
  const miles = { low: 100, moderate: 0, high: 0, severe: 0, no_travel: 0, ...overrides.miles }
  return {
    id,
    forced: false,
    distance_mi: Object.values(miles).reduce((a, b) => a + b, 0),
    duration_s: overrides.duration_s ?? 36_000,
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
