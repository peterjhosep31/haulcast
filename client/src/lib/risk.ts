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

/**
 * Heatmap colour scale over the 0-1 risk index.
 *
 * A level's colour holds across its whole band (level / 4 up to the next level),
 * and only blends into the next colour in the last `HEAT_BLEND` of the band. So the
 * heatmap shows the same colour as the checkpoint dots at the same risk, and it
 * never shows less risk than the real level.
 */
const HEAT_BLEND = 0.04

export const HEAT_STOPS: readonly (readonly [index: number, color: string])[] = RISK_LEVELS.flatMap(
  (level, position) => {
    const stops: [number, string][] = [[level.value / 4, level.color]]
    if (position < RISK_LEVELS.length - 1) stops.push([(level.value + 1) / 4 - HEAT_BLEND, level.color])
    return stops
  },
)

/** Opacity by index: a calm day is a faint wash, bad weather stands out. */
export const HEAT_OPACITY: readonly (readonly [index: number, opacity: number])[] = [
  [0, 0.3],
  [0.25, 0.5],
  [0.5, 0.62],
  [1, 0.8],
]

/** Opacity of a cell with no forecast for the chosen hour. */
export const HEAT_UNKNOWN_OPACITY = 0.2
