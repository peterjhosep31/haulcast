import { t } from '../i18n'
import type { Recommendation } from '../types/trip'

/**
 * The reason the server gives for its choice, in the language on screen. The server writes it in
 * English from fixed templates (see server/trips/domain/recommendation.py), and the Spanish
 * patterns in i18n/es.ts match those templates; any other text is shown as it came.
 */
export function recommendationReason(recommendation: Recommendation): string {
  return t(recommendation.reason)
}
