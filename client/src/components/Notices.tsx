import type { TripPlan } from '../types/trip'

/** Things the driver should know before trusting the plan. */
export function Notices({ plan }: { plan: TripPlan }) {
  const notices: string[] = []

  if (plan.routes.length < 3) {
    notices.push(`Only ${plan.routes.length} route${plan.routes.length === 1 ? ' was' : 's were'} found for this trip.`)
  }
  for (const route of plan.routes.filter((r) => r.forced)) {
    notices.push(
      `Route ${route.id} is a detour Haulcast built, because the routing service offered too few alternatives.`,
    )
  }
  for (const route of plan.routes.filter((r) => r.summary.unknown_mi >= 1)) {
    notices.push(
      `Route ${route.id} has about ${Math.round(route.summary.unknown_mi)} miles with no forecast: they are left out of its risk totals.`,
    )
  }

  if (notices.length === 0) return null
  return (
    <ul className="notices">
      {notices.map((text) => (
        <li key={text} className="notice notice--info">
          {text}
        </li>
      ))}
    </ul>
  )
}
