import { RiskBadge } from '../components/RiskBadge'
import { formatDateTime, formatMiles, formatRate, formatWeight, formatWind } from '../lib/format'
import type { Checkpoint, RiskValue } from '../types/trip'

interface Props {
  routeId: string
  checkpoint: Checkpoint
  loadLb: number
  /** Where this checkpoint is in the route (0-based) and how many there are. */
  position: number
  count: number
  /** Moves to the previous (-1) or next (+1) checkpoint of the route. */
  onStep: (delta: -1 | 1) => void
}

export function CheckpointPopup({ routeId, checkpoint, loadLb, position, count, onStep }: Props) {
  const { weather, factors } = checkpoint
  return (
    <div className="popup">
      <p className="popup__title">
        Route {routeId} · {formatMiles(checkpoint.mile)}
      </p>
      <p className="popup__eta">Arrives {formatDateTime(checkpoint.eta)}</p>
      <p className="popup__level">
        <RiskBadge level={checkpoint.level} />
      </p>

      {weather && factors ? (
        <dl className="popup__weather">
          <Condition label="Wind" value={formatWind(weather.wind_mph)} level={factors.wind} />
          <Condition label="Rain" value={formatRate(weather.rain_in_hr)} level={factors.rain} />
          <Condition label="Snow" value={formatRate(weather.snow_in_hr)} level={factors.snow} />
        </dl>
      ) : (
        <p className="popup__note">No forecast is available for this time.</p>
      )}

      {checkpoint.load_rule_applied && (
        <p className="popup__note">The wind level is raised by the rules for a {formatWeight(loadLb)} load.</p>
      )}

      <div className="popup__steps">
        {/* aria-disabled, not disabled: the button keeps the keyboard focus at the end of the route. */}
        <button type="button" aria-disabled={position <= 0} onClick={() => position > 0 && onStep(-1)}>
          Previous
        </button>
        <span aria-live="polite">
          {position + 1} of {count}
        </span>
        <button type="button" aria-disabled={position >= count - 1} onClick={() => position < count - 1 && onStep(1)}>
          Next
        </button>
      </div>
    </div>
  )
}

function Condition({ label, value, level }: { label: string; value: string; level: RiskValue }) {
  return (
    <>
      <dt>{label}</dt>
      <dd>{value}</dd>
      <dd>
        <RiskBadge level={level} />
      </dd>
    </>
  )
}
