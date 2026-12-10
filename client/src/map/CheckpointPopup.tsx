import { RiskBadge } from '../components/RiskBadge'
import { formatDateTime, formatMiles, formatRate, formatWeight, formatWind } from '../lib/format'
import type { Checkpoint, RiskValue } from '../types/trip'

interface Props {
  routeId: string
  checkpoint: Checkpoint
  loadLb: number
}

export function CheckpointPopup({ routeId, checkpoint, loadLb }: Props) {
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
