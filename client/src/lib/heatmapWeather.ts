import type { Conditions, HeatmapCell, LngLat, RiskValue } from '../types/trip'
import { haversineMi } from './geo'

/**
 * How far from a heatmap point a place can be and still take its weather: a little
 * more than half the widest weather grid (0.3 degrees, about 20 miles) plus the gap
 * between points along a route.
 */
export const MAX_CELL_DISTANCE_MI = 25

/** The heatmap point closest to a place, if one is near enough to speak for it. */
export function nearestCell(cells: HeatmapCell[], point: LngLat): HeatmapCell | null {
  let nearest: HeatmapCell | null = null
  let distance = MAX_CELL_DISTANCE_MI
  for (const cell of cells) {
    const gap = haversineMi(point, [cell.lon, cell.lat])
    if (gap <= distance) {
      nearest = cell
      distance = gap
    }
  }
  return nearest
}

const NO_FORECAST: Conditions = { level: null, weather: null, factors: null, load_rule_applied: false }

/** The weather of one hour of the heatmap, in the same shape a checkpoint has. */
export function conditionsAt(cell: HeatmapCell, hour: number): Conditions {
  const wind = cell.wind_mph[hour]
  const rain = cell.rain_in_hr[hour]
  const snow = cell.snow_in_hr[hour]
  const levels = [cell.wind_level[hour], cell.rain_level[hour], cell.snow_level[hour]]
  if (wind == null || rain == null || snow == null || levels.some((level) => level == null)) return NO_FORECAST

  const [windLevel, rainLevel, snowLevel] = levels as RiskValue[]
  return {
    level: Math.max(windLevel, rainLevel, snowLevel) as RiskValue,
    weather: { wind_mph: wind, gust_mph: cell.gust_mph?.[hour] ?? null, rain_in_hr: rain, snow_in_hr: snow },
    factors: { wind: windLevel, rain: rainLevel, snow: snowLevel },
    load_rule_applied: cell.load_rule[hour] === true,
  }
}
