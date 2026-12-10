import { formatRate, formatWeight, formatWindWithGust } from '../lib/format'
import { riskStyle } from '../lib/risk'
import type { Conditions, RiskValue } from '../types/trip'
import { RiskBadge } from './RiskBadge'
import { t } from '../i18n'

/** Wind, rain and snow at a checkpoint, each with its risk level. */
export function CheckpointWeather({ conditions, loadLb }: { conditions: Conditions; loadLb: number }) {
  const { weather, factors } = conditions
  return (
    <>
      {weather && factors ? (
        <dl className="popup__weather">
          <Condition label={t('Wind')} value={formatWindWithGust(weather.wind_mph, weather.gust_mph)} level={factors.wind} />
          <Condition label={t('Rain')} value={formatRate(weather.rain_in_hr)} level={factors.rain} />
          <Condition label={t('Snow')} value={formatRate(weather.snow_in_hr)} level={factors.snow} />
        </dl>
      ) : (
        <p className="popup__note">{t('No forecast is available for this time.')}</p>
      )}

      {conditions.load_rule_applied && (
        <p className="popup__note">{t('The wind level is raised by the rules for a {load} load.', { load: formatWeight(loadLb) })}</p>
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
export function CheckpointWeatherLine({ conditions }: { conditions: Conditions }) {
  const { weather, factors } = conditions
  if (!weather || !factors) return <span className="slider__none">{t('No forecast for this time')}</span>

  const items: { label: string; value: string; level: RiskValue }[] = [
    { label: t('Wind'), value: formatWindWithGust(weather.wind_mph, weather.gust_mph), level: factors.wind },
    { label: t('Rain'), value: formatRate(weather.rain_in_hr), level: factors.rain },
    { label: t('Snow'), value: formatRate(weather.snow_in_hr), level: factors.snow },
  ]
  return (
    <>
      {items.map(({ label, value, level }) => (
        // The dot repeats the level in colour; the title and the badge say it in words.
        <span key={label} className="slider__condition" title={`${label}: ${t(riskStyle(level).label)}`}>
          <i style={{ background: riskStyle(level).color }} aria-hidden="true" />
          {label} {value}
        </span>
      ))}
      <RiskBadge level={conditions.level} />
    </>
  )
}
