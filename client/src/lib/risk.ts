import type { LevelKey, RiskValue } from '../types/trip'

export interface RiskStyle {
  label: string
  /** Fill colour of the level, on the map and in badges. */
  color: string
  /** Text colour that reads on `color` (chosen by APCA contrast). */
  ink: string
  /** Map dot radius in px. The size grows with the level so the colour is never the only cue. */
  radius: number
}

/**
 * The status colours of the data-viz palette, plus a darker one for No Travel.
 *
 * Moderate and High are close in hue (and low-contrast on a light map), so a
 * level is always shown with its name, and bigger dots mean a worse level.
 */
export const RISK_LEVELS: readonly (RiskStyle & { value: RiskValue; key: LevelKey })[] = [
  { value: 0, key: 'low', label: 'Low', color: '#0aac23', ink: '#ffffff', radius: 4 },
  { value: 1, key: 'moderate', label: 'Moderate', color: '#fbb315', ink: '#0b0b0b', radius: 5 },
  { value: 2, key: 'high', label: 'High', color: '#f18a59', ink: '#0b0b0b', radius: 6 },
  { value: 3, key: 'severe', label: 'Severe', color: '#dc3c3d', ink: '#ffffff', radius: 7 },
  { value: 4, key: 'no_travel', label: 'No Travel', color: '#7a1230', ink: '#ffffff', radius: 8 },
]

export const NO_FORECAST: RiskStyle = {
  label: 'No forecast',
  color: '#a3a3a3',
  ink: '#0b0b0b',
  radius: 4,
}

export function riskStyle(level: RiskValue | null): RiskStyle {
  return level === null ? NO_FORECAST : RISK_LEVELS[level]
}

/** Outline that keeps every level visible on the light base map. */
export const DOT_OUTLINE = '#1d2630'
