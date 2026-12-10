import { Marker } from '@vis.gl/react-maplibre'
import type { LngLat } from '../types/trip'

/** Where the form's origin (A) or destination (B) is on the map. */
export function PlacePin({ letter, name, position }: { letter: string; name: string; position: LngLat }) {
  return (
    <Marker longitude={position[0]} latitude={position[1]} anchor="center">
      <div className="place-pin" role="img" aria-label={`${name} (${letter})`}>
        {letter}
      </div>
    </Marker>
  )
}
