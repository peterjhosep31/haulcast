import { localeOf, t } from '../i18n'

export function formatMiles(miles: number, digits = 0): string {
  return `${miles.toLocaleString(localeOf(), { minimumFractionDigits: digits, maximumFractionDigits: digits })} mi`
}

export function formatWeight(pounds: number): string {
  return `${new Intl.NumberFormat(localeOf()).format(Math.round(pounds))} lb`
}

/** Only the digits of what was typed in the load field, at most 6 and without leading zeros. */
export function loadDigits(text: string): string {
  return text.replace(/\D/g, '').slice(0, 6).replace(/^0+(?=\d)/, '')
}

/** The load field's digits with thousands separators: "50000" is "50.000" in Spanish and "50,000" in English. */
export function formatLoadInput(digits: string): string {
  return digits === '' ? '' : new Intl.NumberFormat(localeOf()).format(Number(digits))
}

/** "12 h 05 min", or "45 min" under an hour. */
export function formatDuration(seconds: number): string {
  const totalMinutes = Math.round(seconds / 60)
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  return hours > 0 ? `${hours} h ${String(minutes).padStart(2, '0')} min` : `${minutes} min`
}

/** "Thu, Dec 10, 19:00 MST" (24-hour clock in both languages), in the viewer's time zone unless one is given. */
export function formatDateTime(iso: string, timeZone?: string): string {
  return new Intl.DateTimeFormat(localeOf(), {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZoneName: 'short',
    timeZone,
  }).format(new Date(iso))
}

export function formatTime(iso: string, timeZone?: string): string {
  return new Intl.DateTimeFormat(localeOf(), {
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZone,
  }).format(new Date(iso))
}

/** Short zone name of the viewer, e.g. "MST". */
export function localZoneName(now = new Date()): string {
  const part = new Intl.DateTimeFormat(localeOf(), { timeZoneName: 'short' })
    .formatToParts(now)
    .find((p) => p.type === 'timeZoneName')
  return part?.value ?? ''
}

/** Value for <input type="datetime-local">: local time as YYYY-MM-DDTHH:mm. */
export function toLocalInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  )
}

/** The next full hour after `from`. */
export function nextFullHour(from = new Date()): Date {
  const next = new Date(from)
  next.setMinutes(0, 0, 0)
  next.setHours(next.getHours() + 1)
  return next
}

/** A datetime-local value (local time, no zone) to ISO 8601 UTC, which the API requires. */
export function localInputToIso(value: string): string {
  return new Date(value).toISOString()
}

export function formatWind(mph: number): string {
  return `${mph.toFixed(0)} mph`
}

/** "20 mph (gusts 31 mph)": the gust is left out when it is no stronger than the wind. */
export function formatWindWithGust(windMph: number, gustMph: number | null): string {
  if (gustMph === null || Math.round(gustMph) <= Math.round(windMph)) return formatWind(windMph)
  return `${formatWind(windMph)} (${t('gusts {gust}', { gust: formatWind(gustMph) })})`
}

export function formatRate(inchesPerHour: number): string {
  return `${inchesPerHour.toFixed(2)} in/hr`
}
