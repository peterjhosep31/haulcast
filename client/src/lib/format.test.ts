import { describe, expect, it } from 'vitest'
import { formatDateTime, formatDuration, formatWindWithGust, formatMiles, formatLoadInput, formatWeight, loadDigits, localInputToIso, nextFullHour, toLocalInputValue } from './format'

describe('format', () => {
  it('formats durations in hours and minutes', () => {
    expect(formatDuration(43_500)).toBe('12 h 05 min')
    expect(formatDuration(2_700)).toBe('45 min')
    expect(formatDuration(3_600)).toBe('1 h 00 min')
  })

  it('formats miles and weights with thousands separators', () => {
    expect(formatMiles(1234.4)).toBe('1,234 mi')
    expect(formatWeight(42_000)).toBe('42,000 lb')
  })

  it('shows the load with separators and keeps only its digits', () => {
    expect(formatLoadInput('50000')).toBe('50,000')
    expect(formatLoadInput('')).toBe('')
    expect(loadDigits('50,000')).toBe('50000')
    expect(loadDigits('50.000')).toBe('50000')
    expect(loadDigits('0042abc')).toBe('42')
    expect(loadDigits('1234567890')).toBe('123456')
    expect(loadDigits('0')).toBe('0')
  })

  it('writes a local date for datetime-local inputs', () => {
    expect(toLocalInputValue(new Date(2026, 11, 10, 7, 5))).toBe('2026-12-10T07:05')
  })

  it('rounds the default departure up to the next full hour', () => {
    expect(toLocalInputValue(nextFullHour(new Date(2026, 11, 10, 7, 5)))).toBe('2026-12-10T08:00')
    expect(toLocalInputValue(nextFullHour(new Date(2026, 11, 10, 23, 59)))).toBe('2026-12-11T00:00')
  })

  it('sends the local time as an ISO instant with its zone', () => {
    const iso = localInputToIso('2026-12-10T07:05')
    expect(iso).toMatch(/Z$/)
    expect(new Date(iso).getTime()).toBe(new Date(2026, 11, 10, 7, 5).getTime())
  })

  it('writes the time on a 24-hour clock, with two digits for the hour', () => {
    expect(formatDateTime('2026-12-10T19:00:00Z', 'UTC')).toContain('19:00')
    expect(formatDateTime('2026-12-10T06:05:00Z', 'UTC')).toContain('06:05')
    expect(formatDateTime('2026-12-10T19:00:00Z', 'UTC')).not.toMatch(/AM|PM/)
    expect(formatDateTime('2026-12-10T00:30:00Z', 'UTC')).toContain('00:30')
  })

  it('shows the gust next to the wind only when it is stronger', () => {
    expect(formatWindWithGust(20, 31)).toBe('20 mph (gusts 31 mph)')
    expect(formatWindWithGust(20, 20.4)).toBe('20 mph')
    expect(formatWindWithGust(20, 12)).toBe('20 mph')
    expect(formatWindWithGust(20, null)).toBe('20 mph')
  })
})
