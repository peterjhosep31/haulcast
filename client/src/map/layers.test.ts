import { describe, expect, it } from 'vitest'
import { heatNearMi, heatLayer, heatRadiusMi } from './layers'

describe('heatRadiusMi', () => {
  it('keeps 18 miles for points 10 to 12.5 miles apart', () => {
    expect(heatRadiusMi(10)).toBe(18)
    expect(heatRadiusMi(12.5)).toBe(18)
  })

  it('widens the circles as the points get farther apart, up to a limit', () => {
    expect(heatRadiusMi(25)).toBe(30)
    expect(heatRadiusMi(50)).toBe(45)
    expect(heatRadiusMi(500)).toBe(45)
  })
})

describe('heatNearMi', () => {
  it('is three quarters of the circles\' radius', () => {
    expect(heatNearMi(10)).toBeCloseTo(13.5)
    expect(heatNearMi(50)).toBeCloseTo(33.75)
  })
})

describe('heatLayer', () => {
  it('fades the weather of the routes that are not selected', () => {
    const layer = heatLayer(0, 40, 12, 'B')
    const text = JSON.stringify((layer as { paint: Record<string, unknown> }).paint['circle-opacity'])
    expect(text).toContain('near_B')
    expect(text).not.toContain('near_A')
  })
})
