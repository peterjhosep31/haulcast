import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiPost, asApiError, toApiError } from './client'

describe('asApiError', () => {
  it('keeps an ApiError as it is', () => {
    const error = new ApiError('rate_limited', 'Too many requests.', 429)
    expect(asApiError(error)).toBe(error)
  })

  it('gives anything else a plain message, never its own text', () => {
    for (const thrown of [new TypeError('x is undefined at secret/path.ts:1'), 'boom', null, { key: 'abc' }]) {
      const error = asApiError(thrown)
      expect([error.code, error.message]).toEqual(['unexpected', 'Something unexpected happened. Please try again.'])
    }
  })
})

describe('toApiError', () => {
  it('keeps the code, message and field the server sent', () => {
    const error = toApiError(422, {
      error: { code: 'place_not_found', message: 'We could not find "Nowhere".', field: 'origin' },
    })
    expect([error.code, error.field, error.status]).toEqual(['place_not_found', 'origin', 422])
    expect(error.message).toBe('We could not find "Nowhere".')
  })

  it('keeps validation messages per field', () => {
    const error = toApiError(400, {
      error: { code: 'invalid_request', message: 'Invalid request.', fields: { load_lb: ['Too heavy.'] } },
    })
    expect(error.fields).toEqual({ load_lb: ['Too heavy.'] })
  })

  it('falls back to a generic message when the body is not ours', () => {
    const error = toApiError(500, null)
    expect(error.code).toBe('server_error')
    expect(error.message).not.toMatch(/undefined|null/)
  })
})

describe('toApiError retry-after', () => {
  it('reads how long the server asked to wait', () => {
    const error = toApiError(503, { error: { code: 'weather_limit', message: 'Wait.' } }, '60')
    expect(error.retryAfterS).toBe(60)
  })

  it('ignores a missing or invalid value', () => {
    expect(toApiError(503, null).retryAfterS).toBeUndefined()
    expect(toApiError(503, null, 'soon').retryAfterS).toBeUndefined()
    expect(toApiError(503, null, '0').retryAfterS).toBeUndefined()
  })
})

describe('apiPost', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('fails with a timeout error when the server takes too long', async () => {
    vi.useFakeTimers()
    vi.stubGlobal(
      'fetch',
      (_url: string, init: RequestInit) =>
        new Promise((_resolve, reject) => init.signal?.addEventListener('abort', () => reject(new DOMException('x', 'AbortError')))),
    )
    const result = apiPost('/x/', {}, { timeoutMs: 5_000 })
    const failed = expect(result).rejects.toMatchObject({ code: 'timeout' })
    await vi.advanceTimersByTimeAsync(5_001)
    await failed
  })

  it('rethrows the caller\'s own cancellation, not as a timeout', async () => {
    vi.stubGlobal(
      'fetch',
      (_url: string, init: RequestInit) =>
        new Promise((_resolve, reject) => init.signal?.addEventListener('abort', () => reject(new DOMException('x', 'AbortError')))),
    )
    const controller = new AbortController()
    const result = apiPost('/x/', {}, { signal: controller.signal, timeoutMs: 5_000 })
    controller.abort()
    await expect(result).rejects.toMatchObject({ name: 'AbortError' })
  })

  it('reports an unreachable server', async () => {
    vi.stubGlobal('fetch', () => Promise.reject(new TypeError('Failed to fetch')))
    await expect(apiPost('/x/', {})).rejects.toMatchObject({ code: 'network' })
  })

  it('returns the JSON of a good answer and reads Retry-After from a bad one', async () => {
    vi.stubGlobal('fetch', async () => new Response(JSON.stringify({ ok: 1 }), { status: 200 }))
    await expect(apiPost('/x/', {})).resolves.toEqual({ ok: 1 })

    vi.stubGlobal(
      'fetch',
      async () =>
        new Response(JSON.stringify({ error: { code: 'weather_limit', message: 'Wait.' } }), {
          status: 503,
          headers: { 'Retry-After': '60' },
        }),
    )
    await expect(apiPost('/x/', {})).rejects.toMatchObject({ code: 'weather_limit', retryAfterS: 60 })
  })
})
