import { riskStyle } from '../lib/risk'
import type { RiskValue } from '../types/trip'
import { t } from '../i18n'

/** A risk level as colour and name together: the colour never carries the meaning alone. */
export function RiskBadge({ level }: { level: RiskValue | null }) {
  const style = riskStyle(level)
  return (
    <span className="badge" style={{ background: style.color, color: style.ink }}>
      {t(style.label)}
    </span>
  )
}
