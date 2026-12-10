import { describe, expect, it } from 'vitest'
import { canSuggest, moveActive, normalizeQuery, suggestionsAnnouncement } from './suggestions'

describe('canSuggest', () => {
  it('waits for two characters', () => {
    expect(canSuggest('')).toBe(false)
    expect(canSuggest('d')).toBe(false)
    expect(canSuggest('  d ')).toBe(false)
    expect(canSuggest('da')).toBe(true)
  })
})

describe('normalizeQuery', () => {
  it('trims and collapses spaces', () => {
    expect(normalizeQuery('  Salt   Lake  ')).toBe('Salt Lake')
  })
})

describe('moveActive', () => {
  it('goes to the first option with Down and the last with Up when nothing is highlighted', () => {
    expect(moveActive(-1, 4, 1)).toBe(0)
    expect(moveActive(-1, 4, -1)).toBe(3)
  })

  it('moves one step and wraps around', () => {
    expect(moveActive(1, 4, 1)).toBe(2)
    expect(moveActive(3, 4, 1)).toBe(0)
    expect(moveActive(0, 4, -1)).toBe(3)
  })

  it('has nothing to highlight in an empty list', () => {
    expect(moveActive(-1, 0, 1)).toBe(-1)
    expect(moveActive(2, 0, -1)).toBe(-1)
  })
})

describe('suggestionsAnnouncement', () => {
  it('says what is going on', () => {
    expect(suggestionsAnnouncement(0, true)).toBe('Searching…')
    expect(suggestionsAnnouncement(0, false)).toBe('No cities found.')
    expect(suggestionsAnnouncement(1, false)).toMatch(/^1 suggestion available/)
    expect(suggestionsAnnouncement(5, false)).toMatch(/^5 suggestions available/)
  })
})
