import { useEffect, useId, useRef, useState } from 'react'
import { searchPlaces } from '../lib/api'
import type { Place } from '../lib/types'

interface Props {
  label: string
  value: Place | null
  onChange: (place: Place | null) => void
}

/** Text box with place suggestions from the backend geocoder. */
export function PlaceInput({ label, value, onChange }: Props) {
  const id = useId()
  const [text, setText] = useState(value?.label ?? '')
  const [results, setResults] = useState<Place[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const typed = useRef(false)
  const [shownValue, setShownValue] = useState(value)

  // When the parent sets a new place (e.g. an example trip), show its label.
  if (value !== shownValue) {
    setShownValue(value)
    if (value) setText(value.label)
  }

  useEffect(() => {
    if (!typed.current || text.trim().length < 2 || text === value?.label) return
    const ctrl = new AbortController()
    const timer = setTimeout(() => {
      searchPlaces(text, ctrl.signal)
        .then((r) => {
          setResults(r)
          setActive(0)
          setOpen(true)
          setError(null)
        })
        .catch((e) => {
          if (e.name !== 'AbortError') setError(e.message)
        })
    }, 280)
    return () => {
      clearTimeout(timer)
      ctrl.abort()
    }
  }, [text, value])

  const choose = (p: Place) => {
    typed.current = false
    onChange(p)
    setText(p.label)
    setOpen(false)
  }

  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        value={text}
        placeholder="City or address"
        autoComplete="off"
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        onChange={(e) => {
          typed.current = true
          setText(e.target.value)
          if (value) onChange(null)
        }}
        onFocus={() => results.length && setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => {
          if (!open || !results.length) return
          if (e.key === 'ArrowDown') {
            e.preventDefault()
            setActive((a) => (a + 1) % results.length)
          } else if (e.key === 'ArrowUp') {
            e.preventDefault()
            setActive((a) => (a - 1 + results.length) % results.length)
          } else if (e.key === 'Enter') {
            e.preventDefault()
            choose(results[active])
          } else if (e.key === 'Escape') {
            setOpen(false)
          }
        }}
      />
      {open && results.length > 0 && (
        <ul className="suggestions" id={`${id}-list`} role="listbox">
          {results.map((r, i) => (
            <li
              key={`${r.lat},${r.lon},${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? 'active' : ''}
              onMouseDown={(e) => {
                e.preventDefault()
                choose(r)
              }}
            >
              {r.label}
            </li>
          ))}
        </ul>
      )}
      {error && <div className="field-error">{error}</div>}
    </div>
  )
}
