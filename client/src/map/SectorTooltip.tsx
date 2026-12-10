import { CheckpointWeather } from '../components/CheckpointWeather'
import { RiskBadge } from '../components/RiskBadge'
import { formatDateTime, formatMiles } from '../lib/format'
import type { Checkpoint } from '../types/trip'

interface Props {
  routeId: string
  checkpoint: Checkpoint
  loadLb: number
}

/** What the pointer shows over a stretch of a route: the weather the truck meets there. */
export function SectorTooltip({ routeId, checkpoint, loadLb }: Props) {
  return (
    <div className="popup">
      <p className="popup__title">
        Route {routeId} · {formatMiles(checkpoint.mile)}
      </p>
      <p className="popup__eta">Truck passes here {formatDateTime(checkpoint.eta)}</p>
      <p className="popup__level">
        <RiskBadge level={checkpoint.level} />
      </p>
      <CheckpointWeather checkpoint={checkpoint} loadLb={loadLb} />
      <p className="popup__note">Forecast for when the truck gets here. Click to open.</p>
    </div>
  )
}
