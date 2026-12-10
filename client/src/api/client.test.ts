import { describe, expect, it } from 'vitest'
import { toApiError } from './client'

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
