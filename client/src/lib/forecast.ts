import type { Route, TripPlan } from '../types/trip'
import { t } from '../i18n'

export const HOUR_MS = 3_600_000

/** The last hour of the slider: the heatmap has hours 0 to `hours - 1`. */
export function lastHour(plan: TripPlan): number {
  return Math.max(0, plan.heatmap.hours - 1)
}

/** The instant the slider shows at `hour`. Hour 0 is the current hour (assumption A6). */
export function hourTimeMs(plan: TripPlan, hour: number): number {
  return Date.parse(plan.heatmap.start) + hour * HOUR_MS
}

/** Hours from the start of the heatmap to an instant (may be fractional or negative). */
export function hoursSinceStart(plan: TripPlan, iso: string): number {
  return (Date.parse(iso) - Date.parse(plan.heatmap.start)) / HOUR_MS
}

/**
 * Where the slider starts: the hour of departure, so the first thing on screen is
 * the weather the trip leaves into. A departure beyond the forecast starts at "now".
 */
export function initialHour(plan: TripPlan): { hour: number; outsideWindow: boolean } {
  const offset = hoursSinceStart(plan, plan.departure)
  const last = lastHour(plan)
  if (offset > last + 1) return { hour: 0, outsideWindow: true }
  return { hour: Math.min(last, Math.max(0, Math.floor(offset))), outsideWindow: false }
}

export function hourLabel(hour: number): string {
  return hour === 0 ? t('now') : t('now + {hour} h', { hour })
}

/** The stretch of the slider the route's driving time covers, as 0-1 fractions of the track. */
export function tripWindow(plan: TripPlan, route: Route): { from: number; span: number } | null {
  const etas = route.checkpoints.map((checkpoint) => hoursSinceStart(plan, checkpoint.eta))
  const last = lastHour(plan)
  if (etas.length < 2 || last === 0) return null
  const from = Math.min(last, Math.max(0, etas[0]))
  const to = Math.min(last, Math.max(0, etas[etas.length - 1]))
  return to > from ? { from: from / last, span: (to - from) / last } : null
}
