import { Layer, Map, Marker, Popup, Source, type MapLayerMouseEvent, type MapRef } from '@vis.gl/react-maplibre'
import { setWorkerUrl, type StyleSpecification } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { HeatmapStatus } from '../components/HeatmapStatus'
import { RiskLegend } from '../components/RiskLegend'
import { TimeSlider } from '../components/TimeSlider'
import { useForecastClock } from '../hooks/useForecastClock'
import type { useHeatmap } from '../hooks/useHeatmap'
import { hourTimeMs } from '../lib/forecast'
import { checkpointNear } from '../lib/sector'
import { truckAt } from '../lib/truckPosition'
import type { CheckpointRef, TripPlan, TripPreview } from '../types/trip'
import { CheckpointPopup } from './CheckpointPopup'
import {
  checkpointsGeoJson,
  heatmapGeoJson,
  heatmapLatitude,
  linesBounds,
  previewGeoJson,
  routeTagPositions,
  routesBounds,
  routesGeoJson,
} from './geojson'
import { HeatmapLayer } from './HeatmapLayer'
import { SectorTooltip } from './SectorTooltip'
import { TruckMarker } from './TruckMarker'
import {
  CHECKPOINTS_SOURCE,
  CHECKPOINT_LAYERS,
  HIT_LAYER,
  INTERACTIVE_LAYERS,
  PREVIEW_SOURCE,
  ROUTES_SOURCE,
  checkpointLayers,
  previewLayers,
  routeLayers,
} from './layers'

// MapLibre finds its web worker relative to its own file, which a bundler moves:
// point it at the copy Vite emits, in development and in the build alike.
setWorkerUrl(workerUrl)

// A light, keyless base map: it stays quiet so the risk colours are what stand out.
const MAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'
/** Used when the base map cannot be downloaded: routes and risk still show on a plain background. */
const PLAIN_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#e6eaed' } }],
}
const INITIAL_VIEW = { longitude: -98, latitude: 39, zoom: 3 }

interface Props {
  /** The plan on screen, or null while a new trip's first route is shown instead. */
  plan: TripPlan | null
  /** The new trip's first route, which arrives before its plan. */
  preview: TripPreview | null
  heatmap: ReturnType<typeof useHeatmap>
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

/** The checkpoint whose sector the pointer is over: the dot itself, or the stretch of a route's line. */
function sectorUnder(plan: TripPlan | null, event: MapLayerMouseEvent): CheckpointRef | null {
  const feature = event.features?.[0]
  if (!plan || !feature || isOverlayClick(event)) return null

  if (CHECKPOINT_LAYERS.includes(feature.layer.id)) {
    const { routeId, index } = feature.properties as { routeId: string; index: number }
    return { routeId, index }
  }
  if (feature.layer.id === HIT_LAYER) {
    const route = plan.routes.find((candidate) => candidate.id === (feature.properties as { id: string }).id)
    const checkpoint = route && checkpointNear(route, [event.lngLat.lng, event.lngLat.lat])
    return route && checkpoint ? { routeId: route.id, index: checkpoint.index } : null
  }
  return null
}

const reduceMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

export default function TripMap({ plan, preview, heatmap, selectedId, onSelectRoute, open, onOpenCheckpoint }: Props) {
  const mapRef = useRef<MapRef>(null)
  const [ready, setReady] = useState(false)
  const [pointer, setPointer] = useState(false)
  const [labelsId, setLabelsId] = useState<string | undefined>()
  const [baseMapFailed, setBaseMapFailed] = useState(false)
  // The sector under the pointer changes rarely; the tooltip's position follows the pointer
  // without going through React, so moving the mouse does not redraw the map's components.
  const [hover, setHover] = useState<CheckpointRef | null>(null)
  const tipRef = useRef<HTMLDivElement>(null)
  const clock = useForecastClock(plan)

  const routes = plan?.routes
  const routesData = useMemo(() => (routes ? routesGeoJson(routes) : null), [routes])
  const checkpointsData = useMemo(() => (routes ? checkpointsGeoJson(routes) : null), [routes])
  const tags = useMemo(() => (routes ? routeTagPositions(routes) : {}), [routes])
  const previewData = useMemo(() => (preview && !plan ? previewGeoJson(preview) : null), [preview, plan])
  const heatPoints = plan?.heatmap.cells
  const heatData = useMemo(() => heatmapGeoJson(heatmap.cells), [heatmap.cells])
  const heatLatitude = useMemo(() => heatmapLatitude(heatPoints ?? []), [heatPoints])
  // The slider and the truck work from the moment the plan arrives; the colours fill in as chunks load.
  const hasHeatmap = !!plan && plan.heatmap.hours > 0 && (heatPoints?.length ?? 0) > 0
  const selectedRoute = plan?.routes.find((route) => route.id === selectedId)
  const timeMs = plan ? hourTimeMs(plan, clock.hour) : 0
  const truck = useMemo(() => (selectedRoute ? truckAt(selectedRoute, timeMs) : null), [selectedRoute, timeMs])
  const lines = useMemo(() => (selectedId ? routeLayers(selectedId) : []), [selectedId])
  const dots = useMemo(() => (selectedId ? checkpointLayers(selectedId, open) : []), [selectedId, open])
  const previewLines = useMemo(() => previewLayers(), [])

  // Frame the whole trip when a new plan arrives. Choosing a route does not move the view.
  useEffect(() => {
    if (!ready || !routes) return
    const bounds = routesBounds(routes)
    if (!bounds) return
    mapRef.current?.fitBounds(bounds, { padding: 56, duration: reduceMotion() ? 0 : 900, maxZoom: 11 })
  }, [ready, routes])

  // The first route is framed as soon as it arrives.
  useEffect(() => {
    if (!ready || !preview) return
    const bounds = linesBounds([preview.route.geometry])
    if (!bounds) return
    mapRef.current?.fitBounds(bounds, { padding: 56, duration: reduceMotion() ? 0 : 900, maxZoom: 11 })
  }, [ready, preview])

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

  const openRoute = open ? plan?.routes.find((route) => route.id === open.routeId) : undefined
  const openPosition = open && openRoute ? openRoute.checkpoints.findIndex((c) => c.index === open.index) : -1
  const openCheckpoint = openRoute && openPosition >= 0 ? openRoute.checkpoints[openPosition] : undefined

  // A checkpoint opened from the keyboard (the card's button, Previous/Next) may be off screen.
  useEffect(() => {
    const map = mapRef.current?.getMap()
    if (!map || !openCheckpoint) return
    const at: [number, number] = [openCheckpoint.lon, openCheckpoint.lat]
    if (!map.getBounds().contains(at)) map.easeTo({ center: at, duration: reduceMotion() ? 0 : 400 })
  }, [openCheckpoint])

  const handleMove = useCallback(
    (event: MapLayerMouseEvent) => {
      setPointer((event.features?.length ?? 0) > 0)

      const tip = tipRef.current
      if (tip) {
        const { x, y } = event.point
        const box = tip.parentElement
        tip.style.transform = `translate(${x}px, ${y}px)`
        // Near the right or bottom edge the tooltip opens to the other side of the pointer.
        tip.dataset.flipX = String(!!box && x > box.clientWidth * 0.55)
        tip.dataset.flipY = String(!!box && y > box.clientHeight * 0.5)
      }

      const next = sectorUnder(plan, event)
      setHover((previous) =>
        previous?.routeId === next?.routeId && previous?.index === next?.index ? previous : next,
      )
    },
    [plan],
  )

  const hoverRoute = hover ? plan?.routes.find((route) => route.id === hover.routeId) : undefined
  const hoverCheckpoint = hoverRoute?.checkpoints.find((checkpoint) => checkpoint.index === hover?.index)
  // The open popup already shows its own checkpoint.
  const showHover =
    !!hoverRoute && !!hoverCheckpoint && !(open?.routeId === hover?.routeId && open?.index === hover?.index)

  const stepCheckpoint = (delta: -1 | 1) => {
    const next = openRoute?.checkpoints[openPosition + delta]
    if (open && next) onOpenCheckpoint({ routeId: open.routeId, index: next.index })
  }

  return (
    <div className="map">
      <Map
        ref={mapRef}
        initialViewState={INITIAL_VIEW}
        mapStyle={baseMapFailed ? PLAIN_STYLE : MAP_STYLE}
        interactiveLayerIds={plan ? INTERACTIVE_LAYERS : []}
        cursor={pointer ? 'pointer' : ''}
        onLoad={(event) => {
          setLabelsId(firstLabelLayer(event.target))
          setReady(true)
        }}
        // The style itself did not download (a failed tile is not this): carry on without the base map.
        onError={(event) => {
          const failedSource = (event as { sourceId?: string; tile?: unknown }).sourceId ?? (event as { tile?: unknown }).tile
          if (!ready && !failedSource) setBaseMapFailed(true)
        }}
        onClick={handleClick}
        onMouseMove={handleMove}
        onMouseLeave={() => {
          setPointer(false)
          setHover(null)
        }}
        attributionControl={{ compact: true }}
        style={{ width: '100%', height: '100%' }}
      >
        {previewData && (
          <Source id={PREVIEW_SOURCE} type="geojson" data={previewData}>
            {previewLines.map((layer) => (
              <Layer key={layer.id} {...layer} />
            ))}
          </Source>
        )}

        {plan && routesData && checkpointsData && (
          <>
            {ready && heatmap.cells.length > 0 && (
              <HeatmapLayer
                data={heatData}
                hour={clock.hour}
                latitude={heatLatitude}
                spacingMi={plan.heatmap.spacing_mi}
                beforeId={labelsId}
              />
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

            {open && openCheckpoint && openRoute && (
              <Popup
                longitude={openCheckpoint.lon}
                latitude={openCheckpoint.lat}
                anchor="bottom"
                offset={12}
                maxWidth="300px"
                closeOnClick={false}
                onClose={() => onOpenCheckpoint(null)}
              >
                <CheckpointPopup
                  routeId={open.routeId}
                  checkpoint={openCheckpoint}
                  loadLb={plan.load_lb}
                  position={openPosition}
                  count={openRoute.checkpoints.length}
                  onStep={stepCheckpoint}
                />
              </Popup>
            )}
          </>
        )}
      </Map>
      <div ref={tipRef} className="hover-tip" hidden={!showHover} data-flip-x="false" data-flip-y="false">
        {showHover && plan && hoverRoute && hoverCheckpoint && (
          <div className="hover-tip__body">
            <SectorTooltip routeId={hoverRoute.id} checkpoint={hoverCheckpoint} loadLb={plan.load_lb} />
          </div>
        )}
      </div>
      <RiskLegend />
      {baseMapFailed && (
        <p className="map__note" role="status">
          The base map could not be loaded, so routes are drawn on a plain background.
        </p>
      )}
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
        >
          <HeatmapStatus
            status={heatmap.status}
            loaded={heatmap.cells.length}
            total={heatmap.total}
            error={heatmap.error}
            onRetry={heatmap.retry}
          />
        </TimeSlider>
      )}
    </div>
  )
}
