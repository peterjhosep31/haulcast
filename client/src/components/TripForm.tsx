import { useMemo, useRef, useState, type ChangeEvent, type FormEvent, type ReactNode } from 'react'
import type { ApiError } from '../api/client'
import { formatWeight, localInputToIso, localZoneName, nextFullHour, toLocalInputValue } from '../lib/format'
import { PlaceInput } from './PlaceInput'
import { EMPTY_TRUCK_LB, LEGAL_GROSS_LB, MAX_LOAD_LB, grossWeight } from '../lib/truck'
import { INTERVALS, validate, type FormErrors, type FormValues } from '../lib/validation'
import type { IntervalMi, PlaceSuggestion, TripRequest } from '../types/trip'

interface Props {
  loading: boolean
  /** The last error from the server, shown next to the field it is about. */
  serverError: ApiError | null
  onSubmit: (request: TripRequest) => void
}

// A real trip along I-80, where wind is common: a good first thing to try.
function defaultValues(): FormValues {
  return {
    origin: 'Cheyenne, WY',
    destination: 'Salt Lake City, UT',
    departure: toLocalInputValue(nextFullHour()),
    load_lb: '42000',
    interval_mi: 25,
  }
}

const FIELDS: readonly (keyof FormValues)[] = ['origin', 'destination', 'departure', 'load_lb', 'interval_mi']

function serverFieldErrors(error: ApiError | null): FormErrors {
  const errors: FormErrors = {}
  if (!error) return errors
  for (const [name, messages] of Object.entries(error.fields ?? {})) {
    if ((FIELDS as readonly string[]).includes(name) && messages[0]) errors[name as keyof FormValues] = messages[0]
  }
  if (error.field && (FIELDS as readonly string[]).includes(error.field)) {
    errors[error.field as keyof FormValues] = error.message
  }
  return errors
}

type PlaceField = 'origin' | 'destination'

const pointOf = (place: PlaceSuggestion | null, text: string): [number, number] | undefined =>
  place && place.label === text.trim() ? [place.lat, place.lon] : undefined

export function TripForm({ loading, serverError, onSubmit }: Props) {
  const [values, setValues] = useState(defaultValues)
  // The cities picked from the suggestions. A city typed by hand has no entry: the server looks it up.
  const [picked, setPicked] = useState<Record<PlaceField, PlaceSuggestion | null>>({ origin: null, destination: null })
  const [submitted, setSubmitted] = useState(false)
  // Fields edited since the current server error, whose server message no longer applies.
  const [edited, setEdited] = useState<{ error: ApiError | null; fields: Set<string> }>({
    error: null,
    fields: new Set(),
  })
  const formRef = useRef<HTMLFormElement>(null)

  const zone = useMemo(() => localZoneName(), [])
  const load = Number(values.load_lb)
  const hasLoad = values.load_lb.trim() !== '' && !Number.isNaN(load)
  const overweight = hasLoad && grossWeight(load) > LEGAL_GROSS_LB

  const clientErrors = submitted ? validate(values) : {}
  const editedFields = edited.error === serverError ? edited.fields : new Set<string>()
  const fromServer = serverFieldErrors(serverError)
  const errors: FormErrors = { ...clientErrors }
  for (const [name, message] of Object.entries(fromServer)) {
    if (!editedFields.has(name) && !errors[name as keyof FormValues]) errors[name as keyof FormValues] = message
  }
  const hasFieldError = Object.keys(fromServer).length > 0
  const generalError = serverError && !hasFieldError ? serverError.message : null

  function update<K extends keyof FormValues>(name: K, value: FormValues[K]) {
    setValues((previous) => ({ ...previous, [name]: value }))
    setEdited((previous) => {
      const fields = previous.error === serverError ? new Set(previous.fields) : new Set<string>()
      fields.add(name)
      return { error: serverError, fields }
    })
  }

  const onText = (name: 'departure' | 'load_lb') => (event: ChangeEvent<HTMLInputElement>) =>
    update(name, event.target.value)

  function onPlaceText(name: PlaceField, text: string) {
    update(name, text)
    // Editing a picked city makes it a typed one again.
    setPicked((previous) => (previous[name]?.label === text ? previous : { ...previous, [name]: null }))
  }

  function onPlacePick(name: PlaceField, place: PlaceSuggestion) {
    update(name, place.label)
    setPicked((previous) => ({ ...previous, [name]: place }))
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setSubmitted(true)
    const problems = validate(values)
    const first = FIELDS.find((name) => problems[name])
    if (first) {
      ;(formRef.current?.elements.namedItem(first) as HTMLElement | null)?.focus()
      return
    }
    onSubmit({
      origin: values.origin.trim(),
      destination: values.destination.trim(),
      origin_point: pointOf(picked.origin, values.origin),
      destination_point: pointOf(picked.destination, values.destination),
      departure: localInputToIso(values.departure),
      load_lb: Number(values.load_lb),
      interval_mi: values.interval_mi,
    })
  }

  return (
    <form ref={formRef} className="form" onSubmit={handleSubmit} noValidate>
      <Field id="origin" label="Origin" error={errors.origin}>
        <PlaceInput
          id="origin"
          value={values.origin}
          picked={picked.origin}
          placeholder="Start typing a city (e.g. Dallas)"
          invalid={!!errors.origin}
          describedBy={errors.origin ? 'origin-error' : undefined}
          onChange={(text) => onPlaceText('origin', text)}
          onPick={(place) => onPlacePick('origin', place)}
        />
      </Field>

      <Field id="destination" label="Destination" error={errors.destination}>
        <PlaceInput
          id="destination"
          value={values.destination}
          picked={picked.destination}
          placeholder="Start typing a city (e.g. Denver)"
          invalid={!!errors.destination}
          describedBy={errors.destination ? 'destination-error' : undefined}
          onChange={(text) => onPlaceText('destination', text)}
          onPick={(place) => onPlacePick('destination', place)}
        />
      </Field>

      <Field
        id="departure"
        label="Departure"
        error={errors.departure}
        hint={`Your time zone (${zone}). The forecast is read for the time the truck reaches each point.`}
      >
        <input
          id="departure"
          name="departure"
          type="datetime-local"
          value={values.departure}
          onChange={onText('departure')}
          aria-invalid={!!errors.departure}
          aria-describedby={errors.departure ? 'departure-error' : 'departure-hint'}
        />
      </Field>

      <div className="form__row">
        <Field id="load_lb" label="Load (lb)" error={errors.load_lb}>
          <input
            id="load_lb"
            name="load_lb"
            type="number"
            inputMode="numeric"
            min={1}
            max={MAX_LOAD_LB}
            step={500}
            value={values.load_lb}
            onChange={onText('load_lb')}
            aria-invalid={!!errors.load_lb}
            aria-describedby={errors.load_lb ? 'load_lb-error' : 'load_lb-hint'}
          />
        </Field>

        <Field id="interval_mi" label="Weather point every">
          <select
            id="interval_mi"
            name="interval_mi"
            value={values.interval_mi}
            onChange={(event) => update('interval_mi', Number(event.target.value) as IntervalMi)}
          >
            {INTERVALS.map((miles) => (
              <option key={miles} value={miles}>
                {miles} miles
              </option>
            ))}
          </select>
        </Field>
      </div>

      {hasLoad && (
        <p id="load_lb-hint" className={overweight ? 'notice notice--warning' : 'hint'}>
          {overweight
            ? `Gross weight ${formatWeight(grossWeight(load))} is over the ${formatWeight(LEGAL_GROSS_LB)} legal limit (max load ${formatWeight(LEGAL_GROSS_LB - EMPTY_TRUCK_LB)}). The trip is still planned.`
            : `Gross weight ${formatWeight(grossWeight(load))} with the empty truck (${formatWeight(EMPTY_TRUCK_LB)}); legal limit ${formatWeight(LEGAL_GROSS_LB)}.`}
        </p>
      )}

      {generalError && (
        <p className="notice notice--error" role="alert">
          {generalError}
        </p>
      )}

      <button className="button" type="submit" disabled={loading}>
        {loading ? 'Planning trip…' : 'Plan trip'}
      </button>
    </form>
  )
}

function Field({
  id,
  label,
  error,
  hint,
  children,
}: {
  id: string
  label: string
  error?: string
  hint?: string
  children: ReactNode
}) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children}
      {error ? (
        <p id={`${id}-error`} className="field__error" role="alert">
          {error}
        </p>
      ) : (
        hint && (
          <p id={`${id}-hint`} className="hint">
            {hint}
          </p>
        )
      )}
    </div>
  )
}
