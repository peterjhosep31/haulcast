import type { LayerProps } from '@vis.gl/react-maplibre'
import type { ExpressionSpecification } from 'maplibre-gl'
import { DOT_OUTLINE, HEAT_OPACITY, HEAT_STOPS, HEAT_UNKNOWN_OPACITY, NO_FORECAST, RISK_LEVELS } from '../lib/risk'
import type { Theme } from '../lib/theme'
import type { CheckpointRef } from '../types/trip'
import { nearProperty } from './geojson'

export const ROUTES_SOURCE = 'routes'
export const CHECKPOINTS_SOURCE = 'checkpoints'
export const HEATMAP_SOURCE = 'heatmap'
export const PREVIEW_SOURCE = 'preview'

export const HIT_LAYER = 'routes-hit'
export const CHECKPOINT_LAYERS = ['checkpoints-other', 'checkpoints-selected']
/** Layers that react to the pointer. Checkpoints are listed above the route lines. */
export const INTERACTIVE_LAYERS = [...CHECKPOINT_LAYERS, HIT_LAYER]

// MapLibre expressions are loosely typed arrays; this keeps their building readable.
const expression = (value: unknown) => value as ExpressionSpecification

const byLevel = (pick: (level: (typeof RISK_LEVELS)[number]) => string | number, fallback: string | number) =>
  expression(['match', ['get', 'level'], ...RISK_LEVELS.flatMap((level) => [level.value, pick(level)]), fallback])

const colorByLevel = byLevel((level) => level.color, NO_FORECAST.color)
const radiusByLevel = byLevel((level) => level.radius, NO_FORECAST.radius)

/** Dots grow a little as the map zooms in. */
const radius = (atLow: number, atHigh: number) =>
  expression(['interpolate', ['linear'], ['zoom'], 3, ['*', radiusByLevel, atLow], 9, ['*', radiusByLevel, atHigh]])

const isOpen = (open: CheckpointRef | null) =>
  expression(
    open
      ? ['all', ['==', ['get', 'routeId'], open.routeId], ['==', ['get', 'index'], open.index]]
      : ['==', 1, 0],
  )

const notSelected = (routeId: string, property: string) => expression(['!=', ['get', property], routeId])
const selected = (routeId: string, property: string) => expression(['==', ['get', property], routeId])

const lineLayout = { 'line-cap': 'round', 'line-join': 'round' } as const

/** The route's line and the casing around it: dark on the light map, light on the dark one. */
const LINE_COLORS = {
  light: { line: '#2f3b48', casing: '#ffffff', other: '#a3adb8' },
  dark: { line: '#f1f5f8', casing: '#0f1419', other: '#6f7d89' },
} as const

export function routeLayers(selectedId: string, theme: Theme = 'light'): LayerProps[] {
  const colors = LINE_COLORS[theme]
  return [
    {
      id: 'routes-other',
      type: 'line',
      source: ROUTES_SOURCE,
      filter: notSelected(selectedId, 'id'),
      layout: lineLayout,
      paint: {
        'line-color': colors.other,
        'line-width': expression(['interpolate', ['linear'], ['zoom'], 3, 1.2, 9, 3]),
        'line-opacity': 0.6,
      },
    },
    {
      // Wide and invisible: a comfortable target for clicking a thin line.
      id: HIT_LAYER,
      type: 'line',
      source: ROUTES_SOURCE,
      layout: lineLayout,
      paint: { 'line-color': '#000000', 'line-width': 16, 'line-opacity': 0 },
    },
    {
      id: 'routes-selected-casing',
      type: 'line',
      source: ROUTES_SOURCE,
      filter: selected(selectedId, 'id'),
      layout: lineLayout,
      paint: {
        'line-color': colors.casing,
        'line-width': expression(['interpolate', ['linear'], ['zoom'], 3, 5, 9, 10]),
        'line-opacity': 0.95,
      },
    },
    {
      id: 'routes-selected',
      type: 'line',
      source: ROUTES_SOURCE,
      filter: selected(selectedId, 'id'),
      layout: lineLayout,
      paint: {
        'line-color': colors.line,
        'line-width': expression(['interpolate', ['linear'], ['zoom'], 3, 3, 9, 6]),
      },
    },
  ]
}

/** The first route, alone on the map until the plan arrives: the same look as the selected route. */
export function previewLayers(theme: Theme = 'light'): LayerProps[] {
  const colors = LINE_COLORS[theme]
  return [
    {
      id: 'preview-casing',
      type: 'line',
      source: PREVIEW_SOURCE,
      layout: lineLayout,
      paint: {
        'line-color': colors.casing,
        'line-width': expression(['interpolate', ['linear'], ['zoom'], 3, 5, 9, 10]),
        'line-opacity': 0.95,
      },
    },
    {
      id: 'preview-line',
      type: 'line',
      source: PREVIEW_SOURCE,
      layout: lineLayout,
      paint: {
        'line-color': colors.line,
        'line-width': expression(['interpolate', ['linear'], ['zoom'], 3, 3, 9, 6]),
      },
    },
  ]
}

export function checkpointLayers(selectedId: string, open: CheckpointRef | null): LayerProps[] {
  return [
    {
      id: 'checkpoints-other',
      type: 'circle',
      source: CHECKPOINTS_SOURCE,
      filter: notSelected(selectedId, 'routeId'),
      paint: {
        'circle-radius': radius(0.5, 0.8),
        'circle-color': colorByLevel,
        'circle-opacity': 0.45,
        'circle-stroke-color': DOT_OUTLINE,
        'circle-stroke-width': 1,
        'circle-stroke-opacity': 0.3,
      },
    },
    {
      id: 'checkpoints-selected',
      type: 'circle',
      source: CHECKPOINTS_SOURCE,
      filter: selected(selectedId, 'routeId'),
      paint: {
        'circle-radius': radius(0.8, 1.2),
        'circle-color': colorByLevel,
        'circle-stroke-color': DOT_OUTLINE,
        'circle-stroke-width': expression(['case', isOpen(open), 3.5, 1.5]),
      },
    },
  ]
}

// --- Heatmap -----------------------------------------------------------------
//
// Blurred circles, one per weather cell, each with the colour of its own risk.
// MapLibre's native `heatmap` layer adds up nearby points, so its colour depends
// on how many cells sit close together instead of how risky each one is.

const MIN_HEAT_RADIUS_MI = 18
const MAX_HEAT_RADIUS_MI = 45
const METERS_PER_MILE = 1609.344
const METERS_PER_PIXEL_AT_ZOOM_0 = 78271.517 // 512 px tiles, at the equator

/**
 * The circles' radius on the ground: 18 miles for points 10-12.5 miles apart, wider
 * when the points are farther apart (long trips) so the corridor has no gaps.
 */
export function heatRadiusMi(spacingMi: number): number {
  return Math.min(MAX_HEAT_RADIUS_MI, Math.max(MIN_HEAT_RADIUS_MI, spacingMi * 1.2))
}

/** The circles' radius in px: `heatRadiusMi` on the ground, at every zoom. */
function heatRadius(latitude: number, spacingMi: number): ExpressionSpecification {
  const perZoomStep = (heatRadiusMi(spacingMi) * METERS_PER_MILE) / (METERS_PER_PIXEL_AT_ZOOM_0 * Math.cos((latitude * Math.PI) / 180))
  return expression([
    'interpolate',
    ['exponential', 2],
    ['zoom'],
    3,
    6, // far out the corridor would be a few pixels wide: keep it visible
    6,
    perZoomStep * 2 ** 6,
    12,
    perZoomStep * 2 ** 12,
  ])
}

/** How much of its opacity the weather of a route that is not selected keeps. */
export const OTHER_ROUTE_HEAT = 0.3

/** How far from a route (in miles) a heatmap point still counts as that route's weather. */
export const heatNearMi = (spacingMi: number) => heatRadiusMi(spacingMi) * 0.75

/**
 * The layer for one hour of the slider; its expressions read the property `h{hour}`.
 * The weather around the routes that are not selected is faded so the chosen route stands out.
 */
export function heatLayer(hour: number, latitude: number, spacingMi: number, selectedId: string): LayerProps {
  const key = `h${hour}`
  const value = ['get', key]
  const has = ['has', key]
  return {
    id: 'heatmap-glow',
    type: 'circle',
    source: HEATMAP_SOURCE,
    layout: {
      // The riskiest cells are drawn last, so they are never hidden under calm ones.
      'circle-sort-key': expression(['case', has, value, -1]),
    },
    paint: {
      'circle-radius': heatRadius(latitude, spacingMi),
      'circle-blur': 0.85,
      'circle-color': expression(['case', has, ['interpolate', ['linear'], value, ...HEAT_STOPS.flat()], NO_FORECAST.color]),
      'circle-opacity': expression([
        '*',
        ['case', ['==', ['get', nearProperty(selectedId)], 0], OTHER_ROUTE_HEAT, 1],
        ['case', has, ['interpolate', ['linear'], value, ...HEAT_OPACITY.flat()], HEAT_UNKNOWN_OPACITY],
      ]),
      'circle-pitch-alignment': 'map',
    },
  }
}
