import { describe, expect, it } from 'vitest'
import { toLocalInputValue } from './format'
import { validate, type FormValues } from './validation'

const NOW = new Date(2026, 11, 10, 12, 0)
const at = (hoursFromNow: number) => toLocalInputValue(new Date(NOW.getTime() + hoursFromNow * 3_600_000))
const valid = (overrides: Partial<FormValues> = {}): FormValues => ({
  origin: 'Cheyenne, WY',
  destination: 'Salt Lake City, UT',
  departure: at(1),
  load_lb: '42000',
  interval_mi: 25,
  ...overrides,
})

describe('validate', () => {
  it('accepts a normal trip', () => {
    expect(validate(valid(), NOW)).toEqual({})
  })

  it('asks for both places', () => {
    const errors = validate(valid({ origin: '  ', destination: '' }), NOW)
    expect(Object.keys(errors).sort()).toEqual(['destination', 'origin'])
  })

  it('rejects a departure in the past or over a week away', () => {
    expect(validate(valid({ departure: at(-2) }), NOW).departure).toMatch(/past/)
    expect(validate(valid({ departure: at(24 * 7 + 2) }), NOW).departure).toMatch(/7 days/)
    expect(validate(valid({ departure: '' }), NOW).departure).toBeDefined()
  })

  it('keeps the load between 1 and 80,000 lb', () => {
    expect(validate(valid({ load_lb: '0' }), NOW).load_lb).toBeDefined()
    expect(validate(valid({ load_lb: '80001' }), NOW).load_lb).toBeDefined()
    expect(validate(valid({ load_lb: '' }), NOW).load_lb).toBeDefined()
    expect(validate(valid({ load_lb: '80000' }), NOW)).toEqual({})
  })
})
