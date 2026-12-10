import { formatRate, formatWeight, formatWind } from '../lib/format'
import { riskStyle } from '../lib/risk'
import type { Checkpoint, RiskValue } from '../types/trip'
import { RiskBadge } from './RiskBadge'

/** Wind, rain and snow at a checkpoint, each with its risk level. */
export function CheckpointWeather({ checkpoint, loadLb }: { checkpoint: Checkpoint; loadLb: number }) {
  const { weather, factors } = checkpoint
  return (
    <>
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
    </>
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

/** The same conditions on one line, for the strip under the slider. */
export function CheckpointWeatherLine({ checkpoint }: { checkpoint: Checkpoint }) {
  const { weather, factors } = checkpoint
  if (!weather || !factors) return <span className="slider__none">No forecast for this time</span>

  const items: { label: string; value: string; level: RiskValue }[] = [
    { label: 'Wind', value: formatWind(weather.wind_mph), level: factors.wind },
    { label: 'Rain', value: formatRate(weather.rain_in_hr), level: factors.rain },
    { label: 'Snow', value: formatRate(weather.snow_in_hr), level: factors.snow },
  ]
  return (
    <>
      {items.map(({ label, value, level }) => (
        // The dot repeats the level in colour; the title and the badge say it in words.
        <span key={label} className="slider__condition" title={`${label}: ${riskStyle(level).label}`}>
          <i style={{ background: riskStyle(level).color }} aria-hidden="true" />
          {label} {value}
        </span>
      ))}
      <RiskBadge level={checkpoint.level} />
    </>
  )
}
