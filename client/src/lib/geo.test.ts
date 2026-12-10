import { describe, expect, it } from 'vitest'
import { haversineMi, pointAlong } from './geo'
import type { LngLat } from '../types/trip'

describe('geo', () => {
  it('measures miles between two points', () => {
    // Cheyenne to Salt Lake City is about 360 miles as the crow flies.
    expect(haversineMi([-104.82, 41.14], [-111.89, 40.76])).toBeGreaterThan(340)
    expect(haversineMi([-104.82, 41.14], [-111.89, 40.76])).toBeLessThan(380)
    expect(haversineMi([-100, 40], [-100, 40])).toBe(0)
  })

  const line: LngLat[] = [[0, 0], [0, 1], [1, 1]]

  it('finds the point a share of the way along a line, by distance', () => {
    expect(pointAlong(line, 0)).toEqual([0, 0])
    expect(pointAlong(line, 1)).toEqual([1, 1])
    // The two legs are nearly the same length, so the middle is near the corner.
    const [x, y] = pointAlong(line, 0.5)
    expect(x).toBeLessThan(0.1)
    expect(y).toBeCloseTo(1, 0)
  })

  it('stays on the line when the share is out of range', () => {
    expect(pointAlong(line, -1)).toEqual([0, 0])
    expect(pointAlong(line, 5)).toEqual([1, 1])
  })
})
