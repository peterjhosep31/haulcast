import { DOT_OUTLINE, NO_FORECAST, RISK_LEVELS } from '../lib/risk'

const ENTRIES = [...RISK_LEVELS, { ...NO_FORECAST, value: -1, key: 'unknown' }]

/** The key to the checkpoint dots. Bigger dots are worse levels, so colour is never the only cue. */
export function RiskLegend() {
  return (
    <div className="legend" role="group" aria-label="Checkpoint risk legend">
      <p className="legend__title">Checkpoint risk</p>
      <ul>
        {ENTRIES.map((entry) => (
          <li key={entry.key}>
            <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
              <circle cx="10" cy="10" r={entry.radius + 1} fill={entry.color} stroke={DOT_OUTLINE} strokeWidth="1.5" />
            </svg>
            {entry.label}
          </li>
        ))}
      </ul>
    </div>
  )
}
