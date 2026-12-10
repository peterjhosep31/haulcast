import { CheckpointWeather } from '../components/CheckpointWeather'
import { RiskBadge } from '../components/RiskBadge'
import { formatDateTime, formatMiles } from '../lib/format'
import type { Checkpoint } from '../types/trip'
import { t } from '../i18n'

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
  return (
    <div className="popup">
      <p className="popup__title">
        {t('Route {id}', { id: routeId })} · {formatMiles(checkpoint.mile)}
      </p>
      <p className="popup__eta">{t('Arrives {time}', { time: formatDateTime(checkpoint.eta) })}</p>
      <p className="popup__level">
        <RiskBadge level={checkpoint.level} />
      </p>

      <CheckpointWeather conditions={checkpoint} loadLb={loadLb} />

      <div className="popup__steps">
        {/* aria-disabled, not disabled: the button keeps the keyboard focus at the end of the route. */}
        <button type="button" aria-disabled={position <= 0} onClick={() => position > 0 && onStep(-1)}>
          {t('Previous')}
        </button>
        <span aria-live="polite">
          {t('{position} of {count}', { position: position + 1, count })}
        </span>
        <button type="button" aria-disabled={position >= count - 1} onClick={() => position < count - 1 && onStep(1)}>
          {t('Next')}
        </button>
      </div>
    </div>
  )
}
