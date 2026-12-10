import { DOT_OUTLINE, NO_FORECAST, RISK_LEVELS } from '../lib/risk'
import { t } from '../i18n'

const ENTRIES = [...RISK_LEVELS, { ...NO_FORECAST, value: -1, key: 'unknown' }]

/**
 * The key to the colours. The dots and the shaded area use the same scale but show
 * different moments, which is easy to mix up, so the legend says so.
 */
export function RiskLegend() {
  return (
    <div className="legend" role="group" aria-label={t('Risk legend')}>
      <p className="legend__title">{t('Risk level')}</p>
      <ul>
        {ENTRIES.map((entry) => (
          <li key={entry.key}>
            <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
              <circle cx="10" cy="10" r={entry.radius + 1} fill={entry.color} stroke={DOT_OUTLINE} strokeWidth="1.5" />
            </svg>
            {t(entry.label)}
          </li>
        ))}
      </ul>
      <p className="legend__note">
        <strong>{t('Dots:')}</strong> {t('risk when the truck arrives.')}
      </p>
      <p className="legend__note">
        <strong>{t('Shaded area:')}</strong> {t('risk at the time on the slider.')}
      </p>
    </div>
  )
}
