import { formatDateTime, formatWeight } from '../lib/format'
import { recommendedRoute } from '../lib/routes'
import type { CheckpointRef, Route, TripPlan } from '../types/trip'
import { Notices } from './Notices'
import { Recommendation } from './Recommendation'
import { RouteCard } from './RouteCard'

interface Props {
  plan: TripPlan
  selectedId: string | null
  onSelect: (routeId: string) => void
  /** Opens a checkpoint on the map. */
  onOpenCheckpoint: (ref: CheckpointRef) => void
  /** A newer plan is being fetched: this one is shown dimmed. */
  stale: boolean
}

/** Best route first, routes that cross No Travel conditions last. */
function inRankOrder(plan: TripPlan): Route[] {
  const order = [...plan.recommendation.ranking, ...plan.recommendation.excluded]
  const position = (id: string) => (order.includes(id) ? order.indexOf(id) : order.length)
  return [...plan.routes].sort((a, b) => position(a.id) - position(b.id) || a.id.localeCompare(b.id))
}

export function Results({ plan, selectedId, onSelect, onOpenCheckpoint, stale }: Props) {
  const best = recommendedRoute(plan)

  return (
    <div className={`results${stale ? ' results--stale' : ''}`} aria-busy={stale}>
      <section aria-labelledby="trip-title">
        <h2 id="trip-title" className="places">
          {plan.origin.name} → {plan.destination.name}
        </h2>
        <p className="places__meta">
          Departs {formatDateTime(plan.departure)} · load {formatWeight(plan.load_lb)}
        </p>
      </section>

      <Recommendation plan={plan} />
      <Notices plan={plan} />

      <section aria-label="Routes">
        <ul className="cards">
          {inRankOrder(plan).map((route) => (
            <li key={route.id}>
              <RouteCard
                route={route}
                best={best}
                recommended={route.id === plan.recommendation.route_id}
                excluded={plan.recommendation.excluded.includes(route.id)}
                selected={route.id === selectedId}
                onSelect={() => onSelect(route.id)}
                onViewCheckpoints={() => {
                  const first = route.checkpoints[0]
                  if (first) onOpenCheckpoint({ routeId: route.id, index: first.index })
                }}
              />
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
