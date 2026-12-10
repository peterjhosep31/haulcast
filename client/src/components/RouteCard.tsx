import { formatDateTime, formatDuration, formatMiles } from '../lib/format'
import { RISK_LEVELS } from '../lib/risk'
import { compareToBest } from '../lib/routes'
import type { Route } from '../types/trip'
import { RiskBadge } from './RiskBadge'
import { t } from '../i18n'

const UNKNOWN_COLOR = '#c4cbd1'
const ALWAYS_LISTED = new Set(['high', 'severe'])

interface Props {
  route: Route
  /** The recommended route, to compare this one against. */
  best: Route | undefined
  recommended: boolean
  excluded: boolean
  selected: boolean
  onSelect: () => void
  /** Opens the route's first checkpoint on the map: the way in for the keyboard. */
  onViewCheckpoints: () => void
}

function milesLabel(miles: number): string {
  return miles > 0 && miles < 1 ? '<1 mi' : formatMiles(miles)
}

export function RouteCard({ route, best, recommended, excluded, selected, onSelect, onViewCheckpoints }: Props) {
  const { summary } = route
  const segments = [
    ...RISK_LEVELS.map((level) => ({
      key: level.key,
      label: t(level.label),
      color: level.color,
      miles: summary.miles_by_level[level.key],
    })),
    { key: 'unknown', label: t('No forecast'), color: UNKNOWN_COLOR, miles: summary.unknown_mi },
  ]
  const total = segments.reduce((sum, segment) => sum + segment.miles, 0)
  const listed = segments.filter((segment) => segment.miles > 0 || ALWAYS_LISTED.has(segment.key))
  const barDescription = segments
    .filter((segment) => segment.miles > 0)
    .map((segment) => `${segment.label} ${milesLabel(segment.miles)}`)
    .join(', ')

  let comparison: string | null = null
  if (excluded) comparison = t('Left out of the recommendation: it crosses No Travel conditions.')
  else if (best && !recommended) comparison = compareToBest(route, best)

  return (
    <article className={`card${selected ? ' card--selected' : ''}`} onClick={onSelect}>
      <header className="card__header">
        <button type="button" className="card__select" aria-pressed={selected}>
          <span className="tag-letter" aria-hidden="true">
            {route.id}
          </span>
          {t('Route {id}', { id: route.id })}
        </button>
        {recommended && <span className="pill pill--best">{t('Recommended')}</span>}
        {route.forced && <span className="pill">{t('Detour')}</span>}
      </header>

      <p className="card__stats">
        <strong>{formatMiles(route.distance_mi)}</strong> · <strong>{formatDuration(route.duration_s)}</strong>
      </p>
      {route.rests.length > 0 && (
        <p className="card__rests">
          {t('{driving} driving + {rest} rest', {
            driving: formatDuration(route.driving_s),
            rest: formatDuration(route.required_rest_s),
          })}
        </p>
      )}
      <p className="card__arrival">{t('Arrives {time}', { time: formatDateTime(route.arrival) })}</p>

      <div
        className="bar"
        role="img"
        aria-label={t('Miles by risk level: {description}', { description: barDescription || t('no forecast data') })}
      >
        {segments
          .filter((segment) => segment.miles > 0)
          .map((segment) => (
            <span
              key={segment.key}
              className="bar__segment"
              style={{ flexGrow: segment.miles / total, background: segment.color }}
            />
          ))}
      </div>

      {/* The miles by level only for the route being looked at: the others stay short, so the three fit on screen. */}
      {selected && (
        <dl className="miles">
          {listed.map((segment) => (
            <div key={segment.key} className="miles__row">
              <dt>
                <span className="swatch" style={{ background: segment.color }} aria-hidden="true" />
                {segment.label}
              </dt>
              <dd>{milesLabel(segment.miles)}</dd>
            </div>
          ))}
        </dl>
      )}

      <p className="card__risk">
        <span>
          {t('Average risk')}{' '}
          <strong>{summary.average_risk === null ? t('unknown') : `${summary.average_risk.toFixed(2)} / 3`}</strong>
        </span>
        <span>
          {t('Worst')} <RiskBadge level={summary.max_level} />
        </span>
      </p>

      {comparison && <p className="card__comparison">{comparison}</p>}

      {selected && (
        <button
          type="button"
          className="card__action"
          onClick={(event) => {
            event.stopPropagation()
            onViewCheckpoints()
          }}
        >
          {t('View checkpoints on the map')}
        </button>
      )}
    </article>
  )
}
