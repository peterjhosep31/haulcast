import type { Route, TripPlan } from '../types/trip'
import { t } from '../i18n'
import { formatDuration } from './format'

export function routeById(plan: TripPlan | null, id: string | null | undefined): Route | undefined {
  return plan?.routes.find((route) => route.id === id)
}

/** The route the server recommends, if any. */
export function recommendedRoute(plan: TripPlan): Route | undefined {
  return routeById(plan, plan.recommendation.route_id)
}

/** Position of a route in the server's ranking: 1 is the best. */
export function rankOf(plan: TripPlan, routeId: string): number | null {
  const position = plan.recommendation.ranking.indexOf(routeId)
  return position === -1 ? null : position + 1
}

const SIGNIFICANT_SECONDS = 60
const SIGNIFICANT_MILES = 0.5
const SIGNIFICANT_RISK = 0.05

/**
 * How a route differs from the recommended one, in plain words:
 * "25 min faster, but 40 more Severe miles".
 *
 * The server's reason only compares the winner with the runner-up, so this
 * tells the driver what each of the other routes gives up or gains.
 */
export function compareToBest(route: Route, best: Route): string {
  const pros: string[] = []
  const cons: string[] = []

  const seconds = route.duration_s - best.duration_s
  if (Math.abs(seconds) >= SIGNIFICANT_SECONDS) {
    const time = formatDuration(Math.abs(seconds))
    ;(seconds < 0 ? pros : cons).push(seconds < 0 ? t('{time} faster', { time }) : t('{time} slower', { time }))
  }

  for (const key of ['severe', 'high'] as const) {
    const miles = route.summary.miles_by_level[key] - best.summary.miles_by_level[key]
    if (Math.abs(miles) < SIGNIFICANT_MILES) continue
    const rounded = Math.max(1, Math.round(Math.abs(miles)))
    const text =
      key === 'severe'
        ? miles < 0
          ? t('{n} fewer Severe miles', { n: rounded })
          : t('{n} more Severe miles', { n: rounded })
        : miles < 0
          ? t('{n} fewer High miles', { n: rounded })
          : t('{n} more High miles', { n: rounded })
    ;(miles < 0 ? pros : cons).push(text)
  }

  const { average_risk: average } = route.summary
  const bestAverage = best.summary.average_risk
  if (average !== null && bestAverage !== null) {
    const difference = average - bestAverage
    if (Math.abs(difference) >= SIGNIFICANT_RISK) (difference < 0 ? pros : cons).push(difference < 0 ? t('lower average risk') : t('higher average risk'))
  }

  if (route.summary.has_no_travel) cons.push(t('crosses No Travel conditions'))

  if (pros.length && cons.length) return capitalize(t('{pros}, but {cons}', { pros: pros.join(', '), cons: cons.join(', ') }))
  if (cons.length) return capitalize(cons.join(', '))
  if (pros.length) return capitalize(pros.join(', '))
  return t('Similar to the recommended route')
}

function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** Routes this close in length and time are, for a driver, the same trip. */
const SAME_TRIP_MILES = (distance: number) => Math.max(3, distance * 0.04)
const SAME_TRIP_SECONDS = (duration: number) => Math.max(300, duration * 0.05)

export interface SimilarGroup {
  ids: string[]
  /** The largest difference in length and in time between two routes of the group. */
  miles: number
  seconds: number
}

/**
 * Groups of routes that are nearly the same trip (within 4% of the miles and 5% of the time, at
 * least 3 miles and 5 minutes), so the cards can say why their numbers hardly differ. A route is in
 * a group when it is close to any route of it.
 */
export function similarRoutes(routes: Route[]): SimilarGroup[] {
  const close = (a: Route, b: Route) =>
    Math.abs(a.distance_mi - b.distance_mi) <= SAME_TRIP_MILES(Math.max(a.distance_mi, b.distance_mi)) &&
    Math.abs(a.duration_s - b.duration_s) <= SAME_TRIP_SECONDS(Math.max(a.duration_s, b.duration_s))

  const groups: Route[][] = []
  for (const route of routes) {
    const joined = groups.filter((group) => group.some((member) => close(member, route)))
    const merged = [route, ...joined.flat()]
    for (const group of joined) groups.splice(groups.indexOf(group), 1)
    groups.push(merged)
  }

  return groups
    .filter((group) => group.length > 1)
    .map((group) => {
      const miles = group.map((route) => route.distance_mi)
      const seconds = group.map((route) => route.duration_s)
      return {
        ids: group.map((route) => route.id).sort(),
        miles: Math.max(...miles) - Math.min(...miles),
        seconds: Math.max(...seconds) - Math.min(...seconds),
      }
    })
}
