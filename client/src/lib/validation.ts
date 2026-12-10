import type { IntervalMi } from '../types/trip'
import { MAX_LOAD_LB } from './truck'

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

  if (!values.origin.trim()) errors.origin = 'Enter where the trip starts.'
  else if (values.origin.length > 200) errors.origin = 'Use at most 200 characters.'

  if (!values.destination.trim()) errors.destination = 'Enter where the trip ends.'
  else if (values.destination.length > 200) errors.destination = 'Use at most 200 characters.'

  const departure = new Date(values.departure)
  if (!values.departure || Number.isNaN(departure.getTime())) {
    errors.departure = 'Choose a departure date and time.'
  } else if (departure.getTime() < now.getTime() - GRACE_MS) {
    errors.departure = 'Departure cannot be in the past.'
  } else if (departure.getTime() > now.getTime() + MAX_AHEAD_MS) {
    errors.departure = 'Departure must be within the next 7 days.'
  }

  const load = Number(values.load_lb)
  if (values.load_lb.trim() === '' || Number.isNaN(load)) errors.load_lb = 'Enter the load weight in pounds.'
  else if (load < 1 || load > MAX_LOAD_LB) {
    errors.load_lb = `The load must be between 1 and ${MAX_LOAD_LB.toLocaleString('en-US')} lb.`
  }

  return errors
}
