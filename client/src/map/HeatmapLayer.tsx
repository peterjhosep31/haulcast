import { Layer, Source } from '@vis.gl/react-maplibre'
import { useMemo } from 'react'
import { type Collection, type PointGeometry } from './geojson'
import { HEATMAP_SOURCE, heatLayer } from './layers'

interface Props {
  data: Collection<PointGeometry, Record<string, number>>
  /** The slider hour: the only thing that changes while the slider moves. */
  hour: number
  latitude: number
  /** The selected route: the weather around the other routes is faded. */
  selectedId: string
  /** Miles between the points, to size the circles. */
  spacingMi: number
  /** Draw below this style layer (the base map's first label), so names stay readable. */
  beforeId?: string
}

export function HeatmapLayer({ data, hour, latitude, selectedId, spacingMi, beforeId }: Props) {
  const layer = useMemo(() => heatLayer(hour, latitude, spacingMi, selectedId), [hour, latitude, spacingMi, selectedId])
  return (
    <Source id={HEATMAP_SOURCE} type="geojson" data={data}>
      <Layer {...layer} beforeId={beforeId} />
    </Source>
  )
}
