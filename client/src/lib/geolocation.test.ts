import { describe, expect, it } from 'vitest'
import { locationFailureMessage, type LocationFailure } from './geolocation'

describe('locationFailureMessage', () => {
  const failures: LocationFailure[] = [1, 2, 3, 'unsupported', 'outside']

  it('says something different for each failure, and always what to do', () => {
    const messages = failures.map(locationFailureMessage)
    expect(new Set(messages).size).toBe(failures.length)
    for (const message of messages) expect(message).toMatch(/origin/i)
  })

  it('tells a denied permission apart from a timeout', () => {
    expect(locationFailureMessage(1)).toMatch(/permission/i)
    expect(locationFailureMessage(3)).toMatch(/too long/i)
  })
})
