import type { LayerProps } from '@vis.gl/react-maplibre'
import type { ExpressionSpecification } from 'maplibre-gl'
import { DOT_OUTLINE, NO_FORECAST, RISK_LEVELS } from '../lib/risk'
import type { CheckpointRef } from '../types/trip'

export const ROUTES_SOURCE = 'routes'
export const CHECKPOINTS_SOURCE = 'checkpoints'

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

export function routeLayers(selectedId: string): LayerProps[] {
  return [
    {
      id: 'routes-other',
      type: 'line',
      source: ROUTES_SOURCE,
      filter: notSelected(selectedId, 'id'),
      layout: lineLayout,
      paint: {
        'line-color': '#8a96a3',
        'line-width': expression(['interpolate', ['linear'], ['zoom'], 3, 1.5, 9, 4]),
        'line-opacity': 0.9,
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
        'line-color': '#ffffff',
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
        'line-color': '#2f3b48',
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
        'circle-opacity': 0.85,
        'circle-stroke-color': DOT_OUTLINE,
        'circle-stroke-width': 1,
        'circle-stroke-opacity': 0.5,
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
