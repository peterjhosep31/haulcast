import { describe, expect, it } from 'vitest'
import type { LngLat } from '../types/trip'
import { isNearLine, sampleLine } from './heatFocus'

// A straight road along latitude 40 from -105 to -104 (about 53 miles).
const road: LngLat[] = Array.from({ length: 101 }, (_, i) => [-105 + i / 100, 40])

describe('sampleLine', () => {
  it('keeps a point about every step and both ends', () => {
    const samples = sampleLine(road, 5)
    expect(samples[0]).toEqual(road[0])
    expect(samples[samples.length - 1]).toEqual(road[road.length - 1])
    expect(samples.length).toBeGreaterThan(10)
    expect(samples.length).toBeLessThan(120)
  })

  it('fills in long straight segments', () => {
    const samples = sampleLine([[-106, 41], [-104, 41]], 1.5) // ~104 miles with no vertex in between
    expect(samples.length).toBeGreaterThan(60)
    expect(isNearLine([-105, 41.05], samples, 5)).toBe(true)
  })

  it('handles empty and single-point lines', () => {
    expect(sampleLine([])).toEqual([])
    expect(sampleLine([[-100, 40]])).toEqual([[-100, 40]])
  })
})

describe('isNearLine', () => {
  const samples = sampleLine(road, 1.5)

  it('is true on the road and a few miles beside it', () => {
    expect(isNearLine([-104.5, 40], samples, 10)).toBe(true)
    expect(isNearLine([-104.5, 40.1], samples, 10)).toBe(true) // ~7 miles north
  })

  it('is false farther than the limit', () => {
    expect(isNearLine([-104.5, 40.3], samples, 10)).toBe(false) // ~21 miles north
    expect(isNearLine([-103, 40], samples, 10)).toBe(false)
  })

  it('is false for a line with no points', () => {
    expect(isNearLine([-104.5, 40], [], 10)).toBe(false)
  })
})
