import { formatDuration } from '../lib/format'
import { recommendedRoute } from '../lib/routes'
import type { TripPlan } from '../types/trip'
import { t } from '../i18n'

interface Notice {
  text: string
  action?: { label: string; run: () => void }
}

const RULES = 'a 30-minute break after 8 hours of driving and 10 hours off after 11 hours'

interface Props {
  plan: TripPlan
  /** A new plan is being worked out: the actions wait for it. */
  busy: boolean
  /** Plans the same trip with the legal rests, or without them. */
  onRests: (include: boolean) => void
}


/** Things the driver should know before trusting the plan. */
export function Notices({ plan, busy, onRests }: Props) {
  const notices: Notice[] = []

  if (plan.routes.length < 3) {
    notices.push({
      text:
        plan.routes.length === 1
          ? t('Only 1 route was found for this trip.')
          : t('Only {count} routes were found for this trip.', { count: plan.routes.length }),
    })
  }
  for (const route of plan.routes.filter((r) => r.forced)) {
    notices.push({
      text: t('Route {id} is a detour Haulcast built, because the routing service offered too few alternatives.', { id: route.id }),
    })
  }
  for (const route of plan.routes.filter((r) => r.summary.unknown_mi >= 1)) {
    notices.push({
      text: t('Route {id} has about {miles} miles with no forecast: they are left out of its risk totals.', {
        id: route.id,
        miles: Math.round(route.summary.unknown_mi),
      }),
    })
  }

  if (plan.include_rests) {
    notices.push({
      text: t('Arrival times include the legal rests: {rules}.', { rules: t(RULES) }),
      action: { label: t('Remove the rests'), run: () => onRests(false) },
    })
  } else {
    const route = recommendedRoute(plan) ?? plan.routes.find((r) => r.required_rest_s > 0)
    if (route && route.required_rest_s > 0) {
      notices.push({
        text: t('Route {id} takes {driving} of driving. US rules require {rules}: {rest} of rest on this route. The times shown assume no stops.', {
          id: route.id,
          driving: formatDuration(route.driving_s),
          rules: t(RULES),
          rest: formatDuration(route.required_rest_s),
        }),
        action: { label: t('Add legal rest breaks'), run: () => onRests(true) },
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
