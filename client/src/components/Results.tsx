import { useEffect, useRef } from 'react'
import { formatDateTime, formatWeight } from '../lib/format'
import { recommendedRoute } from '../lib/routes'
import type { CheckpointRef, Route, TripPlan } from '../types/trip'
import { Notices } from './Notices'
import { Recommendation } from './Recommendation'
import { RouteCard } from './RouteCard'
import { t } from '../i18n'

interface Props {
  plan: TripPlan
  selectedId: string | null
  onSelect: (routeId: string) => void
  /** Opens a checkpoint on the map. */
  onOpenCheckpoint: (ref: CheckpointRef) => void
  /** A newer plan is being fetched: this one is shown dimmed. */
  stale: boolean
  /** Shows the trip form again. Given only while the form is out of the way. */
  onEdit?: () => void
  /** Plans the same trip with the legal rests (true) or without them. */
  onRests: (include: boolean) => void
}

/** Best route first, routes that cross No Travel conditions last. */
function inRankOrder(plan: TripPlan): Route[] {
  const order = [...plan.recommendation.ranking, ...plan.recommendation.excluded]
  const position = (id: string) => (order.includes(id) ? order.indexOf(id) : order.length)
  return [...plan.routes].sort((a, b) => position(a.id) - position(b.id) || a.id.localeCompare(b.id))
}

export function Results({ plan, selectedId, onSelect, onOpenCheckpoint, stale, onEdit, onRests }: Props) {
  const best = recommendedRoute(plan)
  const title = useRef<HTMLHeadingElement>(null)

  // The form that had the keyboard focus folds away with the plan: the focus goes to the answer.
  useEffect(() => {
    if (document.activeElement === document.body || document.activeElement?.closest('[hidden]')) {
      title.current?.focus({ preventScroll: true })
    }
  }, [plan])

  return (
    <div className={`results${stale ? ' results--stale' : ''}`} aria-busy={stale}>
      <section aria-labelledby="trip-title">
        <div className="places__row">
          <h2 id="trip-title" ref={title} tabIndex={-1} className="places">
            {plan.origin.name} → {plan.destination.name}
          </h2>
          {onEdit && (
            <button type="button" className="places__edit" onClick={onEdit}>
              {t('Edit trip')}
            </button>
          )}
        </div>
        <p className="places__meta">
          {t('Departs {time} · load {load}', { time: formatDateTime(plan.departure), load: formatWeight(plan.load_lb) })}
        </p>
      </section>

      <Recommendation plan={plan} />
      <Notices plan={plan} busy={stale} onRests={onRests} />

      <section aria-label={t('Routes')}>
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
