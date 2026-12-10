const API_URL = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')

/** An error from the Haulcast API, or from reaching it. `message` is safe to show. */
export class ApiError extends Error {
  readonly code: string
  readonly status: number
  /** The one field the error is about (e.g. a place that was not found). */
  readonly field?: string
  /** Validation messages per field. */
  readonly fields?: Record<string, string[]>
  /** Seconds the server asked to wait before trying again (`Retry-After`). */
  readonly retryAfterS?: number

  constructor(
    code: string,
    message: string,
    status = 0,
    details: { field?: string; fields?: Record<string, string[]>; retryAfterS?: number } = {},
  ) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.field = details.field
    this.fields = details.fields
    this.retryAfterS = details.retryAfterS
  }
}

interface ErrorBody {
  error?: { code?: string; message?: string; field?: string; fields?: Record<string, string[]> }
}

export interface RequestOptions {
  /** Cancels the request: the promise rejects with the signal's own error. */
  signal?: AbortSignal
  /** Gives up after this long with a `timeout` error. */
  timeoutMs?: number
}

export function apiPost<T>(path: string, body: unknown, options: RequestOptions = {}): Promise<T> {
  return request<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }, options)
}

export function apiGet<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return request<T>(path, { method: 'GET' }, options)
}

async function request<T>(path: string, init: RequestInit, { signal, timeoutMs }: RequestOptions): Promise<T> {
  // One controller for both reasons to stop: the caller cancels, or the time is up.
  const controller = new AbortController()
  let timedOut = false
  const abort = () => controller.abort(signal?.reason)
  if (signal?.aborted) abort()
  signal?.addEventListener('abort', abort, { once: true })
  const timer = timeoutMs === undefined ? undefined : setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)

  try {
    let response: Response
    try {
      response = await fetch(`${API_URL}/api${path}`, { ...init, signal: controller.signal })
    } catch (error) {
      if (timedOut) throw new ApiError('timeout', 'The server took too long to answer. Please try again.')
      if (signal?.aborted) throw error
      throw new ApiError('network', 'Could not reach the server. Check your connection and try again.')
    }

    const data: unknown = await response.json().catch(() => null)
    if (response.ok) return data as T
    throw toApiError(response.status, data as ErrorBody | null, response.headers.get('Retry-After'))
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', abort)
  }
}

/** Any failure as an ApiError: the ones the client did not expect get a plain message. */
export function asApiError(error: unknown): ApiError {
  return error instanceof ApiError
    ? error
    : new ApiError('unexpected', 'Something unexpected happened. Please try again.')
}

export function toApiError(status: number, body: ErrorBody | null, retryAfter?: string | null): ApiError {
  const error = body?.error
  const seconds = retryAfter === null || retryAfter === undefined ? NaN : Number(retryAfter)
  const retryAfterS = Number.isFinite(seconds) && seconds > 0 ? seconds : undefined
  if (error?.code && error.message) {
    return new ApiError(error.code, error.message, status, { field: error.field, fields: error.fields, retryAfterS })
  }
  return new ApiError('server_error', 'Something went wrong on the server. Please try again.', status, { retryAfterS })
}
