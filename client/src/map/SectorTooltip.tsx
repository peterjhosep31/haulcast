import { CheckpointWeather, CheckpointWeatherLine } from '../components/CheckpointWeather'
import { RiskBadge } from '../components/RiskBadge'
import { formatDateTime, formatMiles } from '../lib/format'
import type { Checkpoint, Conditions } from '../types/trip'
import { t } from '../i18n'

interface Props {
  routeId: string
  checkpoint: Checkpoint
  loadLb: number
  /** The slider's time as text, and the weather of this stretch at that time (null: none to show). */
  slider: { time: string; conditions: Conditions | null; loading: boolean }
}

/**
 * What the pointer shows over a stretch of a route: the weather there at the slider's
 * time, and what the truck will meet when it gets there.
 */
export function SectorTooltip({ routeId, checkpoint, loadLb, slider }: Props) {
  return (
    <div className="popup">
      <p className="popup__title">
        {t('Route {id}', { id: routeId })} · {formatMiles(checkpoint.mile)}
      </p>

      <p className="popup__eta">{t('At {time} (slider)', { time: slider.time })}</p>
      {slider.conditions ? (
        <>
          <p className="popup__level">
            <RiskBadge level={slider.conditions.level} />
          </p>
          <CheckpointWeather conditions={slider.conditions} loadLb={loadLb} />
        </>
      ) : (
        <p className="popup__note">{slider.loading ? t('Loading the weather here…') : t('No forecast is available here.')}</p>
      )}

      <p className="popup__eta popup__eta--next">{t('Truck passes here {time}', { time: formatDateTime(checkpoint.eta) })}</p>
      <p className="popup__line">
        <CheckpointWeatherLine conditions={checkpoint} />
      </p>
      <p className="popup__note">{t('Click to open.')}</p>
    </div>
  )
}
