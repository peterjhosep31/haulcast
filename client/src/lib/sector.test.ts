import { describe, expect, it } from 'vitest'
import { makeCheckpoint, makeRoute } from '../test-utils'
import type { LngLat } from '../types/trip'
import { checkpointAtMile, checkpointNear, lineMileNear } from './sector'

// A straight road north along longitude -105 with a checkpoint every 25 miles: a degree
// of latitude is about 69 miles, so the line ends near latitude 42.45 and has only two vertices.
const MI_PER_DEG = 69.09
const at = (mile: number): LngLat => [-105, 41 + mile / MI_PER_DEG]
const route = makeRoute('A', {
  geometry: [at(0), at(100)],
  checkpoints: [0, 25, 50, 75, 100].map((mile, index) =>
    makeCheckpoint({ index, mile, lat: at(mile)[1], lon: -105 }),
  ),
})

describe('lineMileNear', () => {
  it('finds the mile of a point beside the road, even between two far apart vertices', () => {
    expect(lineMileNear(route, at(50))).toBeCloseTo(50, 0)
    expect(lineMileNear(route, [-104.9, 41 + 30 / MI_PER_DEG])).toBeCloseTo(30, 0)
  })

  it('clamps to the ends of the road', () => {
    expect(lineMileNear(route, at(-20))).toBe(0)
    expect(lineMileNear(route, at(130))).toBeCloseTo(100, 0)
  })

  it('uses the scale of the checkpoints, not of the line', () => {
    const scaled = makeRoute('A', {
      geometry: [at(0), at(100)],
      checkpoints: [makeCheckpoint({ index: 0, mile: 0 }), makeCheckpoint({ index: 1, mile: 98 })],
    })
    expect(lineMileNear(scaled, at(50))).toBeCloseTo(49, 0)
  })

  it('follows the right stretch of a road that comes back near itself', () => {
    // Up the road, across, and back down 3 miles to the east: the same latitudes twice.
    const loop = makeRoute('A', {
      geometry: [at(0), at(60), [-104.95, at(60)[1]], [-104.95, at(0)[1]]],
      checkpoints: [makeCheckpoint({ index: 0, mile: 0 }), makeCheckpoint({ index: 1, mile: 123 })],
    })
    const back = lineMileNear(loop, [-104.95, at(30)[1]])
    expect(back).toBeGreaterThan(90)
  })

  it('has nothing to measure on a route without a line or checkpoints', () => {
    expect(lineMileNear(makeRoute('A', { geometry: [at(0)] }), at(5))).toBe(0)
  })
})

describe('checkpointAtMile', () => {
  it('picks the nearest checkpoint, the earlier one on a tie', () => {
    expect(checkpointAtMile(route, 30)?.mile).toBe(25)
    expect(checkpointAtMile(route, 40)?.mile).toBe(50)
    expect(checkpointAtMile(route, 37.5)?.mile).toBe(25)
    expect(checkpointAtMile(route, 500)?.mile).toBe(100)
  })

  it('has none for a route without checkpoints', () => {
    expect(checkpointAtMile(makeRoute('A', { checkpoints: [] }), 10)).toBeNull()
  })
})

describe('checkpointNear', () => {
  it('gives the checkpoint of the sector the point is in', () => {
    expect(checkpointNear(route, at(65))?.mile).toBe(75)
    expect(checkpointNear(route, [-104.99, at(10)[1]])?.mile).toBe(0)
  })
})
