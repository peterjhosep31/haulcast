import { describe, expect, it } from 'vitest'
import { heatRadiusMi } from './layers'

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
