export const MIN_QUERY_CHARS = 2
import { t } from '../i18n'

/** What is sent to the server: the text with its spaces collapsed. */
export function normalizeQuery(text: string): string {
  return text.trim().replace(/\s+/g, ' ')
}

/** Suggestions start once there is enough to match; one letter would match half the country. */
export function canSuggest(text: string): boolean {
  return normalizeQuery(text).length >= MIN_QUERY_CHARS
}

/**
 * The next highlighted option for an arrow key: -1 is "none", and the list wraps around.
 * With no highlight, Down goes to the first option and Up to the last.
 */
export function moveActive(active: number, count: number, delta: 1 | -1): number {
  if (count <= 0) return -1
  if (active < 0) return delta === 1 ? 0 : count - 1
  return (active + delta + count) % count
}

/** What a screen reader hears when the list changes. */
export function suggestionsAnnouncement(count: number, loading: boolean): string {
  if (loading) return t('Searching…')
  if (count === 0) return t('No cities found.')
  return count === 1
    ? t('1 suggestion available. Use the up and down arrows to choose.')
    : t('{count} suggestions available. Use the up and down arrows to choose.', { count })
}
