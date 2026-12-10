export type Theme = 'light' | 'dark'

const STORAGE_KEY = 'haulcast.theme'

export const isTheme = (value: unknown): value is Theme => value === 'light' || value === 'dark'

/** The theme the driver chose last time, or else the one their system prefers. */
export function initialTheme(
  storage: Pick<Storage, 'getItem'> | null = safeStorage(),
  prefersDark: boolean = prefersDarkScheme(),
): Theme {
  let saved: unknown = null
  try {
    saved = storage?.getItem(STORAGE_KEY) ?? null
  } catch {
    // Storage can be blocked (private mode, strict settings): fall back to the system's choice.
  }
  return isTheme(saved) ? saved : prefersDark ? 'dark' : 'light'
}

/** Whether the driver has picked a theme themselves; if not, the page follows the device. */
export function hasSavedTheme(storage: Pick<Storage, 'getItem'> | null = safeStorage()): boolean {
  try {
    return isTheme(storage?.getItem(STORAGE_KEY))
  } catch {
    return false
  }
}

export const DARK_QUERY = '(prefers-color-scheme: dark)'

export function saveTheme(theme: Theme, storage: Pick<Storage, 'setItem'> | null = safeStorage()): void {
  try {
    storage?.setItem(STORAGE_KEY, theme)
  } catch {
    // Not being able to remember the choice is not worth an error.
  }
}

/** Sets the theme on the page: the stylesheet's `[data-theme='dark']` tokens read it. */
export function applyTheme(theme: Theme, root: HTMLElement = document.documentElement): void {
  root.dataset.theme = theme
}

export const otherTheme = (theme: Theme): Theme => (theme === 'dark' ? 'light' : 'dark')

function prefersDarkScheme(): boolean {
  return typeof window !== 'undefined' && !!window.matchMedia?.(DARK_QUERY).matches
}

function safeStorage(): Storage | null {
  try {
    return typeof window === 'undefined' ? null : window.localStorage
  } catch {
    return null
  }
}
