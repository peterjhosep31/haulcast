import type { TripPlan } from '../types/trip'
import { t } from '../i18n'
import { recommendationReason } from '../lib/recommendation'

/** The answer the driver came for: which route to take, and why. */
export function Recommendation({ plan }: { plan: TripPlan }) {
  const { route_id: routeId } = plan.recommendation
  const reason = recommendationReason(plan.recommendation)

  if (routeId === null) {
    return (
      <section className="recommendation recommendation--stop" aria-labelledby="recommendation-title">
        <p className="eyebrow">{t('No safe route')}</p>
        <h2 id="recommendation-title">{t('Do not travel at this time')}</h2>
        <p>{t('Every route meets No Travel conditions for this departure and load. Try another departure time.')}</p>
        <p className="recommendation__reason">{reason}</p>
      </section>
    )
  }

  return (
    <section className="recommendation" aria-labelledby="recommendation-title">
      <p className="eyebrow">{t('Recommended')}</p>
      <h2 id="recommendation-title">{t('Route {id}', { id: routeId })}</h2>
      <p className="recommendation__reason">{reason}</p>
    </section>
  )
}
