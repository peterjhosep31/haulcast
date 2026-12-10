import { Marker } from '@vis.gl/react-maplibre'
import type { LngLat } from '../types/trip'

/** The truck on the selected route, at the hour the slider shows. */
export function TruckMarker({ position, label }: { position: LngLat; label: string }) {
  return (
    <Marker longitude={position[0]} latitude={position[1]} anchor="center">
      <div className="truck" role="img" aria-label={label}>
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
          <path d="M2 6h12v9H2z" />
          <path d="M14 9h4l3 3v3h-7z" />
          <circle cx="7" cy="17.5" r="2" />
          <circle cx="17" cy="17.5" r="2" />
        </svg>
      </div>
    </Marker>
  )
}
