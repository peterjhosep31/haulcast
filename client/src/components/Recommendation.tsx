import type { TripPlan } from '../types/trip'

/** The answer the driver came for: which route to take, and why. */
export function Recommendation({ plan }: { plan: TripPlan }) {
  const { route_id: routeId, reason } = plan.recommendation

  if (routeId === null) {
    return (
      <section className="recommendation recommendation--stop" aria-labelledby="recommendation-title">
        <p className="eyebrow">No safe route</p>
        <h2 id="recommendation-title">Do not travel at this time</h2>
        <p>Every route meets No Travel conditions for this departure and load. Try another departure time.</p>
        <p className="recommendation__reason">{reason}</p>
      </section>
    )
  }

  return (
    <section className="recommendation" aria-labelledby="recommendation-title">
      <p className="eyebrow">Recommended</p>
      <h2 id="recommendation-title">Route {routeId}</h2>
      <p className="recommendation__reason">{reason}</p>
    </section>
  )
}
