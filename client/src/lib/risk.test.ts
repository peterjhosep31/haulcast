import { describe, expect, it } from 'vitest'
import { HEAT_OPACITY, HEAT_STOPS, RISK_LEVELS } from './risk'

/** The colour the heat scale gives at an index (stops are held, then blended). */
function heatColorAt(index: number): string {
  const stops = HEAT_STOPS
  let found = stops[0]
  for (const stop of stops) if (stop[0] <= index) found = stop
  return found[1]
}

describe('heat scale', () => {
  it('increases strictly over the whole 0-1 index', () => {
    const indexes = HEAT_STOPS.map(([index]) => index)
    expect(indexes[0]).toBe(0)
    expect(indexes[indexes.length - 1]).toBe(1)
    indexes.slice(1).forEach((index, i) => expect(index).toBeGreaterThan(indexes[i]))
  })

  it('uses the colour of the level for every index in its band', () => {
    // floor(index * 4) is the level (the server guarantees it), so the heatmap and the dots agree.
    for (const level of RISK_LEVELS.slice(0, 4)) {
      const inBand = [level.value / 4, level.value / 4 + 0.1, (level.value + 1) / 4 - 0.05]
      for (const index of inBand) expect(heatColorAt(index)).toBe(level.color)
    }
    expect(heatColorAt(1)).toBe(RISK_LEVELS[4].color)
  })

  it('makes a calmer hour fainter than a worse one', () => {
    const opacities = HEAT_OPACITY.map(([, opacity]) => opacity)
    opacities.slice(1).forEach((opacity, i) => expect(opacity).toBeGreaterThanOrEqual(opacities[i]))
    expect(opacities[0]).toBeGreaterThan(0)
    expect(opacities[opacities.length - 1]).toBeLessThanOrEqual(1)
  })
})
