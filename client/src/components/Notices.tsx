import { formatDuration } from '../lib/format'
import { recommendedRoute } from '../lib/routes'
import type { TripPlan } from '../types/trip'

interface Notice {
  text: string
  action?: { label: string; run: () => void }
}

interface Props {
  plan: TripPlan
  /** A new plan is being worked out: the actions wait for it. */
  busy: boolean
  /** Plans the same trip with the legal rests, or without them. */
  onRests: (include: boolean) => void
}

const RULES = 'a 30-minute break after 8 hours of driving and 10 hours off after 11 hours'

/** Things the driver should know before trusting the plan. */
export function Notices({ plan, busy, onRests }: Props) {
  const notices: Notice[] = []

  if (plan.routes.length < 3) {
    notices.push({
      text: `Only ${plan.routes.length} route${plan.routes.length === 1 ? ' was' : 's were'} found for this trip.`,
    })
  }
  for (const route of plan.routes.filter((r) => r.forced)) {
    notices.push({
      text: `Route ${route.id} is a detour Haulcast built, because the routing service offered too few alternatives.`,
    })
  }
  for (const route of plan.routes.filter((r) => r.summary.unknown_mi >= 1)) {
    notices.push({
      text: `Route ${route.id} has about ${Math.round(route.summary.unknown_mi)} miles with no forecast: they are left out of its risk totals.`,
    })
  }

  if (plan.include_rests) {
    notices.push({
      text: `Arrival times include the legal rests: ${RULES}.`,
      action: { label: 'Remove the rests', run: () => onRests(false) },
    })
  } else {
    const route = recommendedRoute(plan) ?? plan.routes.find((r) => r.required_rest_s > 0)
    if (route && route.required_rest_s > 0) {
      notices.push({
        text: `Route ${route.id} takes ${formatDuration(route.driving_s)} of driving. US rules require ${RULES}: ${formatDuration(route.required_rest_s)} of rest on this route. The times shown assume no stops.`,
        action: { label: 'Add legal rest breaks', run: () => onRests(true) },
      })
    }
  }

  if (notices.length === 0) return null
  return (
    <ul className="notices">
      {notices.map(({ text, action }) => (
        <li key={text} className="notice notice--info">
          <span>{text}</span>
          {action && (
            <button type="button" className="notice__action" disabled={busy} onClick={action.run}>
              {action.label}
            </button>
          )}
        </li>
      ))}
    </ul>
  )
}
