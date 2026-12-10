import type { HeatmapChunk, TripPlan, TripPreview, TripRequest } from '../types/trip'
import { apiPost } from './client'

// A cross-country plan took up to ~22 s with the routing service at its slowest.
const PLAN_TIMEOUT_MS = 60_000
const PREVIEW_TIMEOUT_MS = 45_000
const HEATMAP_TIMEOUT_MS = 30_000

/** The most points the server accepts in one heatmap request. */
export const HEATMAP_CHUNK_SIZE = 60

export function previewTrip(request: TripRequest, signal?: AbortSignal): Promise<TripPreview> {
  return apiPost<TripPreview>('/trips/preview/', request, { signal, timeoutMs: PREVIEW_TIMEOUT_MS })
}

export function planTrip(request: TripRequest, signal?: AbortSignal): Promise<TripPlan> {
  return apiPost<TripPlan>('/trips/plan/', request, { signal, timeoutMs: PLAN_TIMEOUT_MS })
}

/** The 0-48 h risk of some of the plan's heatmap points. `start` is the plan's `heatmap.start`. */
export function loadHeatmapChunk(
  cells: { lat: number; lon: number }[],
  start: string,
  loadLb: number,
  signal?: AbortSignal,
  includeGusts = false,
): Promise<HeatmapChunk> {
  return apiPost<HeatmapChunk>(
    '/trips/heatmap/',
    { cells: cells.map((cell) => [cell.lat, cell.lon]), start, load_lb: loadLb, include_gusts: includeGusts },
    { signal, timeoutMs: HEATMAP_TIMEOUT_MS },
  )
}
