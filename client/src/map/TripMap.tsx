import { Layer, Map, Marker, Popup, Source, type MapLayerMouseEvent, type MapRef } from '@vis.gl/react-maplibre'
import { setWorkerUrl } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { RiskLegend } from '../components/RiskLegend'
import { TimeSlider } from '../components/TimeSlider'
import { useForecastClock } from '../hooks/useForecastClock'
import { hourTimeMs } from '../lib/forecast'
import { truckAt } from '../lib/truckPosition'
import type { CheckpointRef, TripPlan } from '../types/trip'
import { CheckpointPopup } from './CheckpointPopup'
import { checkpointsGeoJson, heatmapGeoJson, heatmapLatitude, routeTagPositions, routesBounds, routesGeoJson } from './geojson'
import { HeatmapLayer } from './HeatmapLayer'
import { TruckMarker } from './TruckMarker'
import {
  CHECKPOINTS_SOURCE,
  CHECKPOINT_LAYERS,
  HIT_LAYER,
  INTERACTIVE_LAYERS,
  ROUTES_SOURCE,
  checkpointLayers,
  routeLayers,
} from './layers'

// MapLibre finds its web worker relative to its own file, which a bundler moves:
// point it at the copy Vite emits, in development and in the build alike.
setWorkerUrl(workerUrl)

// A light, keyless base map: it stays quiet so the risk colours are what stand out.
const MAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'
const INITIAL_VIEW = { longitude: -98, latitude: 39, zoom: 3 }

interface Props {
  plan: TripPlan | null
  selectedId: string | null
  onSelectRoute: (id: string) => void
  open: CheckpointRef | null
  onOpenCheckpoint: (ref: CheckpointRef | null) => void
}

/** Clicks on our own HTML on top of the map (tags, popup) must not count as map clicks. */
const isOverlayClick = (event: MapLayerMouseEvent) =>
  event.originalEvent.target instanceof Element &&
  event.originalEvent.target.closest('.route-tag, .maplibregl-popup') !== null

/** The first label layer of the base map: the heatmap goes under it so names stay readable. */
function firstLabelLayer(map: { getStyle(): { layers?: { id: string; type: string }[] } }): string | undefined {
  return map.getStyle().layers?.find((layer) => layer.type === 'symbol')?.id
}

export default function TripMap({ plan, selectedId, onSelectRoute, open, onOpenCheckpoint }: Props) {
  const mapRef = useRef<MapRef>(null)
  const [ready, setReady] = useState(false)
  const [pointer, setPointer] = useState(false)
  const [labelsId, setLabelsId] = useState<string | undefined>()
  const clock = useForecastClock(plan)

  const routes = plan?.routes
  const routesData = useMemo(() => (routes ? routesGeoJson(routes) : null), [routes])
  const checkpointsData = useMemo(() => (routes ? checkpointsGeoJson(routes) : null), [routes])
  const tags = useMemo(() => (routes ? routeTagPositions(routes) : {}), [routes])
  const heatData = useMemo(() => (plan ? heatmapGeoJson(plan.heatmap) : null), [plan])
  const heatLatitude = useMemo(() => (plan ? heatmapLatitude(plan.heatmap) : 39), [plan])
  const hasHeatmap = !!plan && plan.heatmap.hours > 0 && (heatData?.features.length ?? 0) > 0
  const selectedRoute = plan?.routes.find((route) => route.id === selectedId)
  const timeMs = plan ? hourTimeMs(plan, clock.hour) : 0
  const truck = useMemo(() => (selectedRoute ? truckAt(selectedRoute, timeMs) : null), [selectedRoute, timeMs])
  const lines = useMemo(() => (selectedId ? routeLayers(selectedId) : []), [selectedId])
  const dots = useMemo(() => (selectedId ? checkpointLayers(selectedId, open) : []), [selectedId, open])

  // Frame the whole trip when a new plan arrives. Choosing a route does not move the view.
  useEffect(() => {
    if (!ready || !routes) return
    const bounds = routesBounds(routes)
    if (!bounds) return
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    mapRef.current?.fitBounds(bounds, { padding: 56, duration: reduceMotion ? 0 : 900, maxZoom: 11 })
  }, [ready, routes])

  const handleClick = useCallback(
    (event: MapLayerMouseEvent) => {
      if (isOverlayClick(event)) return
      const feature = event.features?.[0]
      if (!feature) return onOpenCheckpoint(null)

      if (CHECKPOINT_LAYERS.includes(feature.layer.id)) {
        const { routeId, index } = feature.properties as { routeId: string; index: number }
        onSelectRoute(routeId)
        onOpenCheckpoint({ routeId, index })
      } else if (feature.layer.id === HIT_LAYER) {
        onSelectRoute((feature.properties as { id: string }).id)
        onOpenCheckpoint(null)
      }
    },
    [onOpenCheckpoint, onSelectRoute],
  )

  const openCheckpoint = open
    ? plan?.routes.find((route) => route.id === open.routeId)?.checkpoints.find((c) => c.index === open.index)
    : undefined

  return (
    <div className="map">
      <Map
        ref={mapRef}
        initialViewState={INITIAL_VIEW}
        mapStyle={MAP_STYLE}
        interactiveLayerIds={plan ? INTERACTIVE_LAYERS : []}
        cursor={pointer ? 'pointer' : ''}
        onLoad={(event) => {
          setLabelsId(firstLabelLayer(event.target))
          setReady(true)
        }}
        onClick={handleClick}
        onMouseMove={(event) => setPointer((event.features?.length ?? 0) > 0)}
        onMouseLeave={() => setPointer(false)}
        attributionControl={{ compact: true }}
        style={{ width: '100%', height: '100%' }}
      >
        {plan && routesData && checkpointsData && (
          <>
            {ready && hasHeatmap && heatData && (
              <HeatmapLayer data={heatData} hour={clock.hour} latitude={heatLatitude} beforeId={labelsId} />
            )}
            <Source id={ROUTES_SOURCE} type="geojson" data={routesData}>
              {lines.map((layer) => (
                <Layer key={layer.id} {...layer} />
              ))}
            </Source>
            <Source id={CHECKPOINTS_SOURCE} type="geojson" data={checkpointsData}>
              {dots.map((layer) => (
                <Layer key={layer.id} {...layer} />
              ))}
            </Source>

            {plan.routes.map((route) => {
              const position = tags[route.id]
              return position ? (
                <Marker key={route.id} longitude={position[0]} latitude={position[1]} anchor="center">
                  <button
                    type="button"
                    className={`route-tag${route.id === selectedId ? ' route-tag--selected' : ''}`}
                    aria-label={`Show route ${route.id}`}
                    aria-pressed={route.id === selectedId}
                    onClick={() => {
                      onSelectRoute(route.id)
                      onOpenCheckpoint(null)
                    }}
                  >
                    {route.id}
                  </button>
                </Marker>
              ) : null
            })}

            {hasHeatmap && truck && selectedRoute && (
              <TruckMarker
                position={truck.position}
                label={`Truck on route ${selectedRoute.id} at the time shown on the slider`}
              />
            )}

            {open && openCheckpoint && (
              <Popup
                longitude={openCheckpoint.lon}
                latitude={openCheckpoint.lat}
                anchor="bottom"
                offset={12}
                maxWidth="300px"
                closeOnClick={false}
                onClose={() => onOpenCheckpoint(null)}
              >
                <CheckpointPopup routeId={open.routeId} checkpoint={openCheckpoint} loadLb={plan.load_lb} />
              </Popup>
            )}
          </>
        )}
      </Map>
      <RiskLegend />
      {plan && hasHeatmap && (
        <TimeSlider
          plan={plan}
          route={selectedRoute}
          hour={clock.hour}
          playing={clock.playing}
          truck={truck}
          outsideWindow={clock.outsideWindow}
          onChange={clock.setHour}
          onTogglePlay={clock.togglePlay}
        />
      )}
    </div>
  )
}
