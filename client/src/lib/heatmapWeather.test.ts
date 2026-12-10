import { describe, expect, it } from 'vitest'
import { makeHeatmapCell } from '../test-utils'
import type { HeatmapCell } from '../types/trip'
import { MAX_CELL_DISTANCE_MI, conditionsAt, nearestCell } from './heatmapWeather'

/** A cell whose hour 0 is calm and hour 1 has wind, rain and snow, with a gap (no forecast) at hour 2. */
function makeCell(lat: number, lon: number): HeatmapCell {
  return {
    ...makeHeatmapCell(lat, lon, [0.05, 0.4, null]),
    wind_mph: [8, 38, null],
    rain_in_hr: [0, 0.04, null],
    snow_in_hr: [0, 0.6, null],
    wind_level: [0, 3, null],
    rain_level: [0, 0, null],
    snow_level: [0, 1, null],
    load_rule: [false, true, false],
  }
}

describe('nearestCell', () => {
  const near = makeCell(41.0, -105.0)
  const far = makeCell(41.0, -104.5) // about 26 miles east
  const cells = [far, near]

  it('picks the closest cell, whatever the order', () => {
    expect(nearestCell(cells, [-104.98, 41.01])).toBe(near)
    expect(nearestCell([near, far], [-104.55, 41.0])).toBe(far)
  })

  it('finds nothing when no cell is close enough to speak for the place', () => {
    expect(nearestCell(cells, [-100, 41])).toBeNull()
    expect(nearestCell([], [-105, 41])).toBeNull()
  })

  it('has a limit measured in miles', () => {
    // A degree of latitude is about 69 miles: this point is 30 miles north of the cell.
    expect(30 / 69.09).toBeGreaterThan(MAX_CELL_DISTANCE_MI / 69.09)
    expect(nearestCell([near], [-105, 41 + 30 / 69.09])).toBeNull()
    expect(nearestCell([near], [-105, 41 + 20 / 69.09])).toBe(near)
  })
})

describe('conditionsAt', () => {
  const cell = makeCell(41, -105)

  it('reads the weather and the levels of an hour, with the worst as the level', () => {
    expect(conditionsAt(cell, 1)).toEqual({
      level: 3,
      weather: { wind_mph: 38, gust_mph: 8, rain_in_hr: 0.04, snow_in_hr: 0.6 },
      factors: { wind: 3, rain: 0, snow: 1 },
      load_rule_applied: true,
    })
  })

  it('shows a calm hour as Low everywhere', () => {
    const calm = conditionsAt(cell, 0)
    expect([calm.level, calm.factors, calm.load_rule_applied]).toEqual([0, { wind: 0, rain: 0, snow: 0 }, false])
  })

  it('has no forecast for a gap, an hour past the end or a cell with no data', () => {
    for (const hour of [2, 3, 48, -1]) {
      expect(conditionsAt(cell, hour)).toEqual({ level: null, weather: null, factors: null, load_rule_applied: false })
    }
  })
})
