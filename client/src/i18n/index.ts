import { useSyncExternalStore } from 'react'
import { PATTERNS, es } from './es'

/**
 * Two languages. The English text of the interface is its own key: `t('Plan trip')` is "Plan trip" in
 * English and whatever `es` says for it in Spanish. A missing translation shows the English text.
 * Placeholders look like `{name}` and are filled from the second argument.
 */
export type Lang = 'en' | 'es'

const STORAGE_KEY = 'haulcast.lang'

export const isLang = (value: unknown): value is Lang => value === 'en' || value === 'es'

/** The language chosen last time, or else the browser's: Spanish for Spanish, English for anything else. */
export function initialLang(
  storage: Pick<Storage, 'getItem'> | null = safeStorage(),
  browserLanguage: string | null = typeof navigator === 'undefined' ? null : navigator.language,
): Lang {
  let saved: unknown = null
  try {
    saved = storage?.getItem(STORAGE_KEY) ?? null
  } catch {
    // Blocked storage: use the browser's language.
  }
  if (isLang(saved)) return saved
  return (browserLanguage ?? '').toLowerCase().startsWith('es') ? 'es' : 'en'
}

/** The text in a language, with its placeholders filled in. */
export function translate(lang: Lang, text: string, params?: Record<string, string | number>): string {
  let result = text
  if (lang === 'es') {
    result = es[text] ?? translatePattern(text) ?? text
  }
  return params ? result.replace(/\{(\w+)\}/g, (match, name: string) => (name in params ? String(params[name]) : match)) : result
}

// Messages the server builds around a name or a number can't be listed one by one.
function translatePattern(text: string): string | null {
  for (const [pattern, spanish] of PATTERNS) {
    const match = pattern.exec(text)
    if (match) {
      return typeof spanish === 'function' ? spanish(match) : spanish.replace(/\$(\d)/g, (_, index: string) => match[Number(index)] ?? '')
    }
  }
  return null
}

let current: Lang = initialLang()
const listeners = new Set<() => void>()

export const getLang = (): Lang => current

export function setLang(next: Lang): void {
  if (next === current) return
  current = next
  applyLang(next)
  try {
    window.localStorage.setItem(STORAGE_KEY, next)
  } catch {
    // Not remembering the choice is not worth an error.
  }
  listeners.forEach((listener) => listener())
}

/** Sets the page's language, for screen readers and spell checkers. */
export function applyLang(lang: Lang = current): void {
  if (typeof document !== 'undefined') document.documentElement.lang = lang
}

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** The language on screen; a component that calls it draws again when the language changes. */
export const useLang = (): Lang => useSyncExternalStore(subscribe, getLang, () => 'en')

/** Translates into the language on screen. */
export const t = (text: string, params?: Record<string, string | number>): string => translate(current, text, params)

/** The `Intl` locale for numbers and dates. */
export const localeOf = (lang: Lang = current): string => (lang === 'es' ? 'es' : 'en-US')

function safeStorage(): Storage | null {
  try {
    return typeof window === 'undefined' ? null : window.localStorage
  } catch {
    return null
  }
}
