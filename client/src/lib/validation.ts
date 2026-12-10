import type { IntervalMi } from '../types/trip'
import { MAX_LOAD_LB } from './truck'
import { localeOf, t } from '../i18n'

export const INTERVALS: readonly IntervalMi[] = [10, 25, 50]

export interface FormValues {
  origin: string
  destination: string
  /** datetime-local value: local time, no zone. */
  departure: string
  load_lb: string
  interval_mi: IntervalMi
}

export type FormErrors = Partial<Record<keyof FormValues, string>>

const GRACE_MS = 5 * 60 * 1000
const MAX_AHEAD_MS = 7 * 24 * 60 * 60 * 1000

/** The same rules the server applies, so mistakes show up before a request is sent. */
export function validate(values: FormValues, now = new Date()): FormErrors {
  const errors: FormErrors = {}

  if (!values.origin.trim()) errors.origin = t('Enter where the trip starts.')
  else if (values.origin.length > 200) errors.origin = t('Use at most 200 characters.')

  if (!values.destination.trim()) errors.destination = t('Enter where the trip ends.')
  else if (values.destination.length > 200) errors.destination = t('Use at most 200 characters.')

  const departure = new Date(values.departure)
  if (!values.departure || Number.isNaN(departure.getTime())) {
    errors.departure = t('Choose a departure date and time.')
  } else if (departure.getTime() < now.getTime() - GRACE_MS) {
    errors.departure = t('Departure cannot be in the past.')
  } else if (departure.getTime() > now.getTime() + MAX_AHEAD_MS) {
    errors.departure = t('Departure must be within the next 7 days.')
  }

  const load = Number(values.load_lb)
  if (values.load_lb.trim() === '' || Number.isNaN(load)) errors.load_lb = t('Enter the load weight in pounds.')
  else if (load < 1 || load > MAX_LOAD_LB) {
    errors.load_lb = t('The load must be between 1 and {max} lb.', { max: MAX_LOAD_LB.toLocaleString(localeOf()) })
  }

  return errors
}
