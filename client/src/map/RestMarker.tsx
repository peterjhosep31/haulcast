import { Marker } from '@vis.gl/react-maplibre'
import { formatDateTime } from '../lib/format'
import type { RestStop } from '../types/trip'
import { t } from '../i18n'

/** A legal rest on the selected route: where the truck stops, and for how long. */
export function RestMarker({ rest, routeId }: { rest: RestStop; routeId: string }) {
  const long = rest.kind === 'off_duty'
  const label = t('Route {id}: {rest} at mile {mile}, {start} to {end}', {
    id: routeId,
    rest: long ? t('10-hour rest') : t('30-minute break'),
    mile: Math.round(rest.mile),
    start: formatDateTime(rest.start),
    end: formatDateTime(rest.end),
  })
  return (
    <Marker longitude={rest.lon} latitude={rest.lat} anchor="center">
      <div className={`rest-stop${long ? ' rest-stop--long' : ''}`} role="img" aria-label={label} title={label}>
        {long ? '10 h' : t('30 min')}
      </div>
    </Marker>
  )
}
