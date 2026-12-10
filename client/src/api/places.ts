import type { PlaceSuggestion } from '../types/trip'
import { apiGet } from './client'

// Suggestions are a convenience: not worth waiting long for.
const SUGGEST_TIMEOUT_MS = 8_000

export async function suggestPlaces(query: string, signal?: AbortSignal): Promise<PlaceSuggestion[]> {
  const data = await apiGet<{ suggestions: PlaceSuggestion[] }>(`/places/suggest/?q=${encodeURIComponent(query)}`, {
    signal,
    timeoutMs: SUGGEST_TIMEOUT_MS,
  })
  return data.suggestions
}

// Naming a clicked point is a convenience too: without a name the trip still uses its coordinates.
const REVERSE_TIMEOUT_MS = 6_000

/** The town or city a point on the map belongs to, at that point. Rejects with the server's reason when it has none. */
export function reversePlace(lat: number, lon: number, signal?: AbortSignal): Promise<PlaceSuggestion> {
  return apiGet<PlaceSuggestion>(`/places/reverse/?lat=${lat.toFixed(5)}&lon=${lon.toFixed(5)}`, {
    signal,
    timeoutMs: REVERSE_TIMEOUT_MS,
  })
}
