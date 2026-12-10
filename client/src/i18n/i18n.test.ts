import { describe, expect, it } from 'vitest'
import { PATTERNS, es } from './es'
import { initialLang, translate } from './index'

// The code of the interface, as text: every file but the tests.
const files = import.meta.glob<string>('../**/*.{ts,tsx}', { query: '?raw', import: 'default', eager: true })

/** Every `t('text')` call in the interface that has a literal text. */
function usedTexts(): Set<string> {
  const found = new Set<string>()
  for (const [file, code] of Object.entries(files)) {
    if (file.includes('.test.') || file.includes('/test/')) continue
    for (const match of code.matchAll(/\bt\(\s*'((?:[^'\\]|\\.)*)'/g)) {
      found.add(match[1].replace(/\\'/g, "'"))
    }
  }
  return found
}

const placeholders = (text: string) => [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort()

describe('the Spanish dictionary', () => {
  it('translates every text the interface asks for', () => {
    const missing = [...usedTexts()].filter((text) => !(text in es))
    expect(missing).toEqual([])
  })

  it('keeps the placeholders of the English text', () => {
    for (const [english, spanish] of Object.entries(es)) {
      expect(placeholders(spanish), english).toEqual(placeholders(english))
    }
  })

  it('has no entry the interface never asks for', () => {
    const used = usedTexts()
    // Texts that reach t() from data (risk levels, server messages) are listed in `fromData`.
    const fromData = new Set([
      'Low', 'Moderate', 'High', 'Severe', 'No Travel', 'No forecast',
      'a 30-minute break after 8 hours of driving and 10 hours off after 11 hours',
      'Some fields are not valid.', 'Too many requests. Please wait a minute and try again.',
      'Enter a place name.', 'The point must be in North America as [latitude, longitude].',
      'The start must be the current hour of the plan.', 'The routing service is not configured.',
      'The routing service is unavailable right now. Please try again later.',
      'No truck route was found between these places.', 'Origin and destination are the same place.',
      'No town or city was found near this point. Pick a point in the US or Canada.',
      'The weather service has reached its request limit. It renews every minute: please try again in a minute.',
      'This field is required.', 'This field may not be blank.', 'A valid number is required.', 'Not a valid string.',
      'The server took too long to answer. Please try again.',
      'Could not reach the server. Check your connection and try again.',
      'Something unexpected happened. Please try again.', 'Something went wrong on the server. Please try again.',
      'The server is not answering. Please try again in a minute.', 'The heatmap could not be loaded.',
    ])
    const unused = Object.keys(es).filter((text) => !used.has(text) && !fromData.has(text))
    expect(unused).toEqual([])
  })
})

describe('translate', () => {
  it('returns the English text for English and for a missing translation', () => {
    expect(translate('en', 'Plan trip')).toBe('Plan trip')
    expect(translate('es', 'A text nobody translated')).toBe('A text nobody translated')
  })

  it('fills the placeholders', () => {
    expect(translate('es', 'Route {id}', { id: 'B' })).toBe('Ruta B')
    expect(translate('en', 'Route {id}', { id: 'B' })).toBe('Route B')
    expect(translate('es', '{miles} miles', {})).toBe('{miles} millas')
  })

  it('translates the recommendation reasons the server writes', () => {
    const cases: [string, string][] = [
      [
        'Fewest Severe miles: 0.0 vs 50.0 on route A, the next best.',
        'Menos millas Severe: 0.0 frente a 50.0 en la ruta A, la siguiente mejor.',
      ],
      [
        'Same Severe miles, fewest High miles: 0.0 vs 12.5 on route B, the next best. It takes 3 h 15 min longer than route A, the fastest.',
        'Mismas millas Severe, menos millas High: 0.0 frente a 12.5 en la ruta B, la siguiente mejor. Elegirla tarda 3 h 15 min más que la ruta A, la más rápida.',
      ],
      [
        'Same Severe and High miles, lowest average risk: 0.20 vs 0.45 on route C, the next best.',
        'Mismas millas Severe y High, menor riesgo medio: 0.20 frente a 0.45 en la ruta C, la siguiente mejor.',
      ],
      [
        'Similar weather risk (average risk within 0.05), shortest travel time: 7 h 18 min vs 10 h 36 min on route C, the next best.',
        'Riesgo de clima similar (riesgo medio a menos de 0.05), menor tiempo de viaje: 7 h 18 min frente a 10 h 36 min en la ruta C, la siguiente mejor.',
      ],
      ['The only route available.', 'La única ruta disponible.'],
    ]
    for (const [english, spanish] of cases) expect(translate('es', english)).toBe(spanish)
  })

  it('translates the server messages that carry a name', () => {
    expect(translate('es', 'No place found for "Zzzz". Try a city and state, e.g. "Dallas, TX".')).toBe(
      'No se encontró ningún lugar para "Zzzz". Prueba con una ciudad y un estado, p. ej. "Dallas, TX".',
    )
    expect(translate('es', 'TomTom returned an error (HTTP 500).')).toBe('TomTom devolvió un error (HTTP 500).')
  })

  it('has a pattern that matches only its own template', () => {
    const unknown = 'Fewest Severe miles: x'
    expect(PATTERNS.some(([pattern]) => pattern.test(unknown))).toBe(false)
  })
})

describe('initialLang', () => {
  const store = (value: string | null) => ({ getItem: () => value })

  it('uses the saved choice first', () => {
    expect(initialLang(store('en'), 'es-PE')).toBe('en')
    expect(initialLang(store('es'), 'en-US')).toBe('es')
  })

  it('follows the browser language when nothing is saved', () => {
    expect(initialLang(store(null), 'es-PE')).toBe('es')
    expect(initialLang(store(null), 'ES')).toBe('es')
    expect(initialLang(store(null), 'en-US')).toBe('en')
    expect(initialLang(store(null), 'fr-FR')).toBe('en')
    expect(initialLang(store(null), null)).toBe('en')
  })

  it('ignores a stored value that is not a language, or storage that fails', () => {
    expect(initialLang(store('de'), 'es')).toBe('es')
    expect(
      initialLang(
        {
          getItem: () => {
            throw new Error('blocked')
          },
        },
        'es',
      ),
    ).toBe('es')
    expect(initialLang(null, 'es')).toBe('es')
  })
})
