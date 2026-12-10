import { useId, useState, type ChangeEvent, type KeyboardEvent } from 'react'
import { usePlaceSuggestions } from '../hooks/usePlaceSuggestions'
import { canSuggest, moveActive, suggestionsAnnouncement } from '../lib/suggestions'
import type { PlaceSuggestion } from '../types/trip'
import { t } from '../i18n'

interface Props {
  id: string
  value: string
  placeholder: string
  /** The suggestion the text currently stands for, if the user picked one. */
  picked: PlaceSuggestion | null
  invalid: boolean
  describedBy?: string
  onChange: (text: string) => void
  onPick: (place: PlaceSuggestion) => void
}

/** A text field that offers matching cities as the user types (the ARIA combobox pattern). */
export function PlaceInput({ id, value, placeholder, picked, invalid, describedBy, onChange, onPick }: Props) {
  const listId = useId()
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)

  // Once a city is picked its label is the text: there is nothing left to suggest.
  const isPicked = picked !== null && picked.label === value
  const { items, loading, failed } = usePlaceSuggestions(value, !isPicked)
  const showing = open && !isPicked && canSuggest(value)
  const expanded = showing && items.length > 0
  const activeIndex = active < items.length ? active : -1
  const optionId = (index: number) => `${listId}-${index}`

  function pick(place: PlaceSuggestion) {
    onPick(place)
    setOpen(false)
    setActive(-1)
  }

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    onChange(event.target.value)
    setActive(-1)
    setOpen(true)
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    switch (event.key) {
      case 'ArrowDown':
      case 'ArrowUp':
        if (items.length === 0) return
        event.preventDefault()
        setOpen(true)
        setActive(moveActive(showing ? activeIndex : -1, items.length, event.key === 'ArrowDown' ? 1 : -1))
        return
      case 'Enter':
        // With an option highlighted Enter chooses it; otherwise it submits the form as usual.
        if (expanded && activeIndex >= 0) {
          event.preventDefault()
          pick(items[activeIndex])
        }
        return
      case 'Escape':
        if (showing) {
          event.preventDefault()
          setOpen(false)
          setActive(-1)
        }
        return
    }
  }

  return (
    <div className="suggest">
      <input
        id={id}
        name={id}
        value={value}
        onChange={handleChange}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={handleKeyDown}
        placeholder={placeholder}
        autoComplete="off"
        autoCapitalize="words"
        spellCheck={false}
        maxLength={200}
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={expanded}
        aria-controls={listId}
        aria-activedescendant={expanded && activeIndex >= 0 ? optionId(activeIndex) : undefined}
        aria-invalid={invalid}
        aria-describedby={describedBy}
      />

      {expanded && (
        // Buttons and options keep the focus in the input: the mouse must not move it.
        <ul id={listId} className="suggest__list" role="listbox" aria-label={t('Suggested cities')} onMouseDown={(event) => event.preventDefault()}>
          {items.map((place, index) => (
            <li
              key={`${place.label}-${place.lat}`}
              id={optionId(index)}
              role="option"
              aria-selected={index === activeIndex}
              className="suggest__option"
              onClick={() => pick(place)}
              onMouseEnter={() => setActive(index)}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}

      {showing && items.length === 0 && !loading && (
        <p className="suggest__note">
          {failed ? t('Suggestions are not available now. You can type the whole place.') : t('No cities found. Check the spelling.')}
        </p>
      )}

      <span className="sr-only" role="status">
        {showing ? suggestionsAnnouncement(items.length, loading && items.length === 0) : ''}
      </span>
    </div>
  )
}
