import { useState, type FormEvent } from 'react'
import type { Place, PlanInput } from '../lib/types'
import { PlaceInput } from './PlaceInput'

interface Props {
  loading: boolean
  onSubmit: (input: PlanInput) => void
}

const EXAMPLES: { name: string; origin: Place; destination: Place }[] = [
  {
    name: 'Dallas → Denver',
    origin: { label: 'Dallas, Texas, United States', lat: 32.7767, lon: -96.797 },
    destination: { label: 'Denver, Colorado, United States', lat: 39.7392, lon: -104.9903 },
  },
  {
    name: 'Denver → Salt Lake City',
    origin: { label: 'Denver, Colorado, United States', lat: 39.7392, lon: -104.9903 },
    destination: { label: 'Salt Lake City, Utah, United States', lat: 40.7608, lon: -111.891 },
  },
  {
    name: 'Charlotte → Wilmington',
    origin: { label: 'Charlotte, North Carolina, United States', lat: 35.2271, lon: -80.8431 },
    destination: { label: 'Wilmington, North Carolina, United States', lat: 34.2104, lon: -77.8868 },
  },
  {
    name: 'Spokane → Seattle',
    origin: { label: 'Spokane, Washington, United States', lat: 47.6588, lon: -117.426 },
    destination: { label: 'Seattle, Washington, United States', lat: 47.6062, lon: -122.3321 },
  },
]

/** Value for <input type="datetime-local"> in the browser's time zone. */
function localInputValue(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export function TripForm({ loading, onSubmit }: Props) {
  const [origin, setOrigin] = useState<Place | null>(EXAMPLES[0].origin)
  const [destination, setDestination] = useState<Place | null>(EXAMPLES[0].destination)
  const [departure, setDeparture] = useState(() => localInputValue(new Date(Date.now() + 5 * 60_000)))
  const [weight, setWeight] = useState('38000')
  const [interval, setIntervalMi] = useState<10 | 25 | 50>(25)
  const [error, setError] = useState<string | null>(null)

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const w = Number(weight)
    if (!origin || !destination) return setError('Pick the origin and destination from the suggestions.')
    if (!Number.isFinite(w) || w < 1000 || w > 150000) return setError('Load weight must be between 1,000 and 150,000 lb.')
    const dep = new Date(departure)
    if (Number.isNaN(dep.getTime())) return setError('Enter a departure date and time.')
    setError(null)
    onSubmit({ origin, destination, departure: dep.toISOString(), weight_lb: w, interval_mi: interval })
  }

  return (
    <form className="trip-form" onSubmit={submit}>
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} />
      <PlaceInput label="Destination" value={destination} onChange={setDestination} />
      <div className="row">
        <div className="field">
          <label htmlFor="departure">Departure</label>
          <input id="departure" type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="weight">Load (lb)</label>
          <input
            id="weight"
            type="number"
            inputMode="numeric"
            min={1000}
            max={150000}
            step={500}
            value={weight}
            onChange={(e) => setWeight(e.target.value)}
          />
        </div>
      </div>
      <div className="field">
        <span className="label">Weather checkpoint every</span>
        <div className="segmented" role="radiogroup" aria-label="Checkpoint interval">
          {([10, 25, 50] as const).map((v) => (
            <button
              type="button"
              key={v}
              role="radio"
              aria-checked={interval === v}
              className={interval === v ? 'on' : ''}
              onClick={() => setIntervalMi(v)}
            >
              {v} mi
            </button>
          ))}
        </div>
      </div>
      <div className="examples">
        {EXAMPLES.map((ex) => (
          <button
            type="button"
            key={ex.name}
            className="chip"
            onClick={() => {
              setOrigin(ex.origin)
              setDestination(ex.destination)
            }}
          >
            {ex.name}
          </button>
        ))}
      </div>
      {error && <div className="form-error">{error}</div>}
      <button className="primary" type="submit" disabled={loading}>
        {loading ? 'Planning…' : 'Plan routes'}
      </button>
    </form>
  )
}
