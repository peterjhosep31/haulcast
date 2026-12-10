import { Layer, Map, Marker, Popup, Source, type MapLayerMouseEvent, type MapRef } from '@vis.gl/react-maplibre'
import { setWorkerUrl } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { HeatmapStatus } from '../components/HeatmapStatus'
import { PickBanner } from '../components/PickBanner'
import { RiskLegend } from '../components/RiskLegend'
import { TimeSlider } from '../components/TimeSlider'
import { useBaseStyle } from '../hooks/useBaseStyle'
import { useForecastClock } from '../hooks/useForecastClock'
import type { useHeatmap } from '../hooks/useHeatmap'
import type { MapPicker } from '../hooks/useMapPicker'
import { FIELD_LETTER } from '../lib/picking'
import { formatDateTime } from '../lib/format'
import { hourTimeMs } from '../lib/forecast'
import { sampleLine } from '../lib/heatFocus'
import { conditionsAt, nearestCell } from '../lib/heatmapWeather'
import { routeById } from '../lib/routes'
import { checkpointNear } from '../lib/sector'
import { truckAt } from '../lib/truckPosition'
import type { Theme } from '../lib/theme'
import type { CheckpointRef, HeatmapCell, Pins, TripPlan, TripPreview } from '../types/trip'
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
import { PlacePin } from './PlacePin'
import { RestMarker } from './RestMarker'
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
  heatNearMi,
  previewLayers,
  routeLayers,
} from './layers'
import { t } from '../i18n'

// MapLibre finds its web worker relative to its own file, which a bundler moves:
// point it at the copy Vite emits, in development and in the build alike.
setWorkerUrl(workerUrl)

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
  /** Picking the ends of a trip: while it is on, a click on the map sets the next end. */
  picker: MapPicker
  /** The places the form has picked, marked A and B. */
  pins: Pins
  theme: Theme
}

/** Clicks on our own HTML on top of the map (tags, popup) must not count as map clicks. */
const isOverlayClick = (event: MapLayerMouseEvent) =>
  event.originalEvent.target instanceof Element &&
  event.originalEvent.target.closest('.route-tag, .maplibregl-popup') !== null

/** The first label layer of the base map: the heatmap goes under it so names stay readable. */
function firstLabelLayer(map: { getStyle(): { layers?: { id: string; type: string }[] } }): string | undefined {
  return map.getStyle().layers?.find((layer) => layer.type === 'symbol')?.id
}

type MapFeature = NonNullable<MapLayerMouseEvent['features']>[number]

/** What a feature of the map stands for: one checkpoint, or the line of one route. */
function featureTarget(feature: MapFeature): { checkpoint: CheckpointRef } | { routeId: string } | null {
  if (CHECKPOINT_LAYERS.includes(feature.layer.id)) {
    const { routeId, index } = feature.properties as { routeId: string; index: number }
    return { checkpoint: { routeId, index } }
  }
  if (feature.layer.id === HIT_LAYER) return { routeId: (feature.properties as { id: string }).id }
  return null
}

/** The checkpoint whose sector the pointer is over: the dot itself, or the stretch of a route's line. */
function sectorUnder(plan: TripPlan | null, event: MapLayerMouseEvent): CheckpointRef | null {
  const feature = event.features?.[0]
  const target = feature && !isOverlayClick(event) ? featureTarget(feature) : null
  if (!plan || !target) return null
  if ('checkpoint' in target) return target.checkpoint

  const route = routeById(plan, target.routeId)
  const checkpoint = route && checkpointNear(route, [event.lngLat.lng, event.lngLat.lat])
  return route && checkpoint ? { routeId: route.id, index: checkpoint.index } : null
}

const reduceMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

export default function TripMap({
  plan,
  preview,
  heatmap,
  selectedId,
  onSelectRoute,
  open,
  onOpenCheckpoint,
  picker,
  pins,
  theme,
}: Props) {
  const mapRef = useRef<MapRef>(null)
  const [ready, setReady] = useState(false)
  const [pointer, setPointer] = useState(false)
  const [labelsId, setLabelsId] = useState<string | undefined>()
  const [baseMapFailed, setBaseMapFailed] = useState(false)
  // The sector under the pointer changes rarely; the tooltip's position follows the pointer
  // without going through React, so moving the mouse does not redraw the map's components.
  const [hover, setHover] = useState<{ ref: CheckpointRef; cell: HeatmapCell | null } | null>(null)
  const tipRef = useRef<HTMLDivElement>(null)
  const clock = useForecastClock(plan)
  const baseStyle = useBaseStyle(theme, baseMapFailed)

  const routes = plan?.routes
  const routesData = useMemo(() => (routes ? routesGeoJson(routes) : null), [routes])
  const checkpointsData = useMemo(() => (routes ? checkpointsGeoJson(routes) : null), [routes])
  const tags = useMemo(() => (routes ? routeTagPositions(routes) : {}), [routes])
  const previewData = useMemo(() => (preview && !plan ? previewGeoJson(preview) : null), [preview, plan])
  const heatPoints = plan?.heatmap.cells
  // Each route as a sparse line, to tell which heatmap points lie on the selected route.
  const routeLines = useMemo(() => Object.fromEntries((routes ?? []).map((route) => [route.id, sampleLine(route.geometry)])), [routes])
  const heatNear = plan ? heatNearMi(plan.heatmap.spacing_mi) : 0
  const heatData = useMemo(() => heatmapGeoJson(heatmap.cells, routeLines, heatNear), [heatmap.cells, routeLines, heatNear])
  const heatLatitude = useMemo(() => heatmapLatitude(heatPoints ?? []), [heatPoints])
  // The slider and the truck work from the moment the plan arrives; the colours fill in as chunks load.
  const hasHeatmap = !!plan && plan.heatmap.hours > 0 && (heatPoints?.length ?? 0) > 0
  const selectedRoute = routeById(plan, selectedId)
  const timeMs = plan ? hourTimeMs(plan, clock.hour) : 0
  const truck = useMemo(() => (selectedRoute ? truckAt(selectedRoute, timeMs) : null), [selectedRoute, timeMs])
  // The weather where the truck is at the slider's time: the heatmap point nearest to it, at that hour.
  const truckCell = useMemo(() => (truck ? nearestCell(heatmap.cells, truck.position) : null), [truck, heatmap.cells])
  const truckWeather = truckCell ? conditionsAt(truckCell, clock.hour) : null
  const weatherLoading = heatmap.status === 'loading' || heatmap.status === 'waiting'
  const lines = useMemo(() => (selectedId ? routeLayers(selectedId, theme) : []), [selectedId, theme])
  const dots = useMemo(() => (selectedId ? checkpointLayers(selectedId, open) : []), [selectedId, open])
  const previewLines = useMemo(() => previewLayers(theme), [theme])

  // Frame the whole trip when a new plan arrives (choosing a route does not move the view),
  // and the first route as soon as it arrives.
  useEffect(() => {
    const bounds = routes ? routesBounds(routes) : preview ? linesBounds([preview.route.geometry]) : null
    if (!ready || !bounds) return
    mapRef.current?.fitBounds(bounds, { padding: 56, duration: reduceMotion() ? 0 : 900, maxZoom: 11 })
  }, [ready, routes, preview])

  const handleClick = useCallback(
    (event: MapLayerMouseEvent) => {
      if (isOverlayClick(event)) return
      if (picker.target) {
        // `wrap` brings a point on another copy of the world back to -180..180.
        const { lat, lng } = event.lngLat.wrap()
        return picker.pick(lat, lng)
      }
      const feature = event.features?.[0]
      const target = feature && featureTarget(feature)
      if (!target) return onOpenCheckpoint(null)

      if ('checkpoint' in target) {
        onSelectRoute(target.checkpoint.routeId)
        onOpenCheckpoint(target.checkpoint)
      } else {
        onSelectRoute(target.routeId)
        onOpenCheckpoint(null)
      }
    },
    [onOpenCheckpoint, onSelectRoute, picker],
  )

  const openRoute = routeById(plan, open?.routeId)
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

      const ref = sectorUnder(plan, event)
      // The weather under the pointer comes from the heatmap point nearest to it.
      const cell = ref ? nearestCell(heatmap.cells, [event.lngLat.lng, event.lngLat.lat]) : null
      setHover((previous) =>
        previous?.ref.routeId === ref?.routeId && previous?.ref.index === ref?.index && previous?.cell === cell
          ? previous
          : ref && { ref, cell },
      )
    },
    [plan, heatmap.cells],
  )

  const hoverRoute = routeById(plan, hover?.ref.routeId)
  const hoverCheckpoint = hoverRoute?.checkpoints.find((checkpoint) => checkpoint.index === hover?.ref.index)
  // The open popup already shows its own checkpoint.
  const showHover =
    !!hoverRoute &&
    !!hoverCheckpoint &&
    !(open?.routeId === hover?.ref.routeId && open?.index === hover?.ref.index)

  const stepCheckpoint = (delta: -1 | 1) => {
    const next = openRoute?.checkpoints[openPosition + delta]
    if (open && next) onOpenCheckpoint({ routeId: open.routeId, index: next.index })
  }

  return (
    <div className="map">
      <Map
        ref={mapRef}
        initialViewState={INITIAL_VIEW}
        mapStyle={baseStyle}
        interactiveLayerIds={plan && !picker.target ? INTERACTIVE_LAYERS : []}
        cursor={picker.target ? 'crosshair' : pointer ? 'pointer' : ''}
        onLoad={(event) => {
          setLabelsId(firstLabelLayer(event.target))
          setReady(true)
        }}
        // The dark map starts on a plain background and swaps to the darkened style a moment later:
        // the heatmap has to go under the labels of the style that is on screen, not of the first one.
        onStyleData={(event) => {
          try {
            setLabelsId(firstLabelLayer(event.target))
          } catch {
            // The style is not ready yet: the next styledata tells.
          }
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
        {pins.origin && <PlacePin letter={FIELD_LETTER.origin} name="Origin" position={pins.origin} />}
        {pins.destination && (
          <PlacePin letter={FIELD_LETTER.destination} name="Destination" position={pins.destination} />
        )}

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
                selectedId={selectedId ?? ''}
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
                    aria-label={t('Show route {id}', { id: route.id })}
                    aria-pressed={route.id === selectedId}
                    onClick={() => {
                      onSelectRoute(route.id)
                      onOpenCheckpoint(null)
                    }}
                  >
                    {t('Route {id}', { id: route.id })}
                  </button>
                </Marker>
              ) : null
            })}

            {selectedRoute?.rests.map((rest) => (
              <RestMarker key={rest.start} rest={rest} routeId={selectedRoute.id} />
            ))}

            {hasHeatmap && truck && selectedRoute && (
              <TruckMarker
                position={truck.position}
                label={t('Truck on route {id} at the time shown on the slider', { id: selectedRoute.id })}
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
            <SectorTooltip
              routeId={hoverRoute.id}
              checkpoint={hoverCheckpoint}
              loadLb={plan.load_lb}
              slider={{
                time: formatDateTime(new Date(timeMs).toISOString()),
                conditions: hover?.cell ? conditionsAt(hover.cell, clock.hour) : null,
                loading: weatherLoading,
              }}
            />
          </div>
        )}
      </div>
      <PickBanner picker={picker} />
      <RiskLegend />
      {baseMapFailed && (
        <p className="map__note" role="status">
          {t('The base map could not be loaded, so routes are drawn on a plain background.')}
        </p>
      )}
      {plan && hasHeatmap && (
        <TimeSlider
          plan={plan}
          route={selectedRoute}
          hour={clock.hour}
          playing={clock.playing}
          truck={truck}
          truckWeather={truckWeather}
          weatherLoading={weatherLoading}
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
