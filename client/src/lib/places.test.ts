import { describe, expect, it } from 'vitest'
import { FIELD_LETTER, pickInstruction, refusalMessage, targetAfterPick } from './picking'
import { coordinateLabel, inServiceArea, pinsOf, placeAtPoint } from './places'

describe('inServiceArea', () => {
  it('covers the US, Canada, Alaska and Hawaii', () => {
    for (const [lat, lon] of [[41.1, -104.8], [43.65, -79.38], [61.2, -149.9], [21.3, -157.8], [18.4, -66.1]]) {
      expect(inServiceArea(lat, lon), `${lat}, ${lon}`).toBe(true)
    }
  })

  it('leaves out Europe, South America and the far south', () => {
    for (const [lat, lon] of [[48.85, 2.35], [-23.5, -46.6], [10, -75], [80, -100]]) {
      expect(inServiceArea(lat, lon), `${lat}, ${lon}`).toBe(false)
    }
  })
})

describe('places from the map', () => {
  it('names a point by its coordinates', () => {
    expect(coordinateLabel(41.14, -104.8202)).toBe('41.140, -104.820')
    expect(placeAtPoint(41.14, -104.8202)).toEqual({ label: '41.140, -104.820', lat: 41.14, lon: -104.8202 })
  })

  it('marks the picked places on the map, longitude first', () => {
    const origin = { label: 'Cheyenne, WY', lat: 41.14, lon: -104.82 }
    expect(pinsOf({ origin, destination: null })).toEqual({ origin: [-104.82, 41.14], destination: null })
  })
})

describe('picking A and then B', () => {
  it('goes on to the destination only after an origin asked for together with it', () => {
    expect(targetAfterPick({ field: 'origin', both: true })).toEqual({ field: 'destination', both: false })
    expect(targetAfterPick({ field: 'origin', both: false })).toBeNull()
    expect(targetAfterPick({ field: 'destination', both: false })).toBeNull()
  })

  it('tells the driver which point to click', () => {
    expect(FIELD_LETTER).toEqual({ origin: 'A', destination: 'B' })
    expect(pickInstruction({ field: 'origin', both: true })).toBe(
      'Click the map to set the origin (A). Then you will pick the destination (B).',
    )
    expect(pickInstruction({ field: 'destination', both: false })).toBe('Click the map to set the destination (B).')
  })

  it('refuses a point the server cannot use, and accepts a failed lookup', () => {
    expect(refusalMessage({ code: 'place_not_found', status: 422, message: 'No town near here.' })).toBe('No town near here.')
    expect(refusalMessage({ code: 'invalid_request', status: 400, message: 'Some fields are not valid.' })).toBe(
      'Pick a point in the US or Canada.',
    )
    for (const status of [0, 429, 502]) {
      expect(refusalMessage({ code: 'x', status, message: 'down' })).toBeNull()
    }
  })
})
