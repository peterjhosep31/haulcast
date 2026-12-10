import { describe, expect, it } from 'vitest'
import { applyTheme, hasSavedTheme, initialTheme, isTheme, otherTheme, saveTheme } from './theme'

const storageWith = (value: string | null) => ({ getItem: () => value })

describe('initialTheme', () => {
  it('uses the saved choice over the system preference', () => {
    expect(initialTheme(storageWith('light'), true)).toBe('light')
    expect(initialTheme(storageWith('dark'), false)).toBe('dark')
  })

  it('follows the system preference when nothing is saved or the value is not a theme', () => {
    expect(initialTheme(storageWith(null), true)).toBe('dark')
    expect(initialTheme(storageWith(null), false)).toBe('light')
    expect(initialTheme(storageWith('sepia'), true)).toBe('dark')
  })

  it('survives blocked storage', () => {
    const blocked = {
      getItem: () => {
        throw new Error('blocked')
      },
    }
    expect(initialTheme(blocked, true)).toBe('dark')
    expect(initialTheme(null, false)).toBe('light')
  })
})

describe('hasSavedTheme', () => {
  it('is true only for a stored theme', () => {
    expect(hasSavedTheme(storageWith('dark'))).toBe(true)
    expect(hasSavedTheme(storageWith(null))).toBe(false)
    expect(hasSavedTheme(storageWith('sepia'))).toBe(false)
    expect(hasSavedTheme(null)).toBe(false)
    expect(
      hasSavedTheme({
        getItem: () => {
          throw new Error('blocked')
        },
      }),
    ).toBe(false)
  })
})

describe('saveTheme', () => {
  it('writes the choice, and ignores blocked storage', () => {
    const written: string[] = []
    saveTheme('dark', { setItem: (_key, value) => void written.push(value) })
    expect(written).toEqual(['dark'])
    expect(() =>
      saveTheme('dark', {
        setItem: () => {
          throw new Error('blocked')
        },
      }),
    ).not.toThrow()
  })
})

describe('theme helpers', () => {
  it('recognises themes and flips them', () => {
    expect(isTheme('dark')).toBe(true)
    expect(isTheme('blue')).toBe(false)
    expect(otherTheme('dark')).toBe('light')
    expect(otherTheme('light')).toBe('dark')
  })

  it('sets the data attribute the stylesheet reads', () => {
    const root = { dataset: {} } as unknown as HTMLElement
    applyTheme('dark', root)
    expect(root.dataset.theme).toBe('dark')
  })
})
