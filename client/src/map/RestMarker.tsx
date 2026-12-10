import { Marker } from '@vis.gl/react-maplibre'
import { formatDateTime } from '../lib/format'
import type { RestStop } from '../types/trip'

/** A legal rest on the selected route: where the truck stops, and for how long. */
export function RestMarker({ rest, routeId }: { rest: RestStop; routeId: string }) {
  const long = rest.kind === 'off_duty'
  const label = `Route ${routeId}: ${long ? '10-hour rest' : '30-minute break'} at mile ${Math.round(rest.mile)}, ${formatDateTime(rest.start)} to ${formatDateTime(rest.end)}`
  return (
    <Marker longitude={rest.lon} latitude={rest.lat} anchor="center">
      <div className={`rest-stop${long ? ' rest-stop--long' : ''}`} role="img" aria-label={label} title={label}>
        {long ? '10 h' : '30 min'}
      </div>
    </Marker>
  )
}
