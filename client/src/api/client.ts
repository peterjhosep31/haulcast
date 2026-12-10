const API_URL = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')

/** An error from the Haulcast API, or from reaching it. `message` is safe to show. */
export class ApiError extends Error {
  readonly code: string
  readonly status: number
  /** The one field the error is about (e.g. a place that was not found). */
  readonly field?: string
  /** Validation messages per field. */
  readonly fields?: Record<string, string[]>

  constructor(
    code: string,
    message: string,
    status = 0,
    details: { field?: string; fields?: Record<string, string[]> } = {},
  ) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.field = details.field
    this.fields = details.fields
  }
}

interface ErrorBody {
  error?: { code?: string; message?: string; field?: string; fields?: Record<string, string[]> }
}

export async function apiPost<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_URL}/api${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal,
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError('network', 'Could not reach the server. Check your connection and try again.')
  }

  const data: unknown = await response.json().catch(() => null)
  if (response.ok) return data as T
  throw toApiError(response.status, data as ErrorBody | null)
}

export function toApiError(status: number, body: ErrorBody | null): ApiError {
  const error = body?.error
  if (error?.code && error.message) {
    return new ApiError(error.code, error.message, status, { field: error.field, fields: error.fields })
  }
  return new ApiError('server_error', 'Something went wrong on the server. Please try again.', status)
}
