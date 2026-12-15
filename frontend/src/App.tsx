import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, fetchPlan, wakeServer } from './lib/api'
import type { Plan, PlanInput } from './lib/types'
import { LEVELS, LEVEL_COLOR, LEVEL_LABEL, rgb } from './lib/format'
import { planForDeparture } from './lib/timeline'
import { MapView, type HoverTarget } from './components/MapView'
import { TripForm } from './components/TripForm'
import { RouteCards } from './components/RouteCards'
import { TimeSlider } from './components/TimeSlider'
import { RiskStrip } from './components/RiskStrip'
import { StormDodger, type DodgerPick } from './components/StormDodger'
import { LoadSensitivity } from './components/LoadSensitivity'

type ServerState = 'waking' | 'ready' | 'unreachable'

export default function App() {
  const [plan, setPlan] = useState<Plan | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [server, setServer] = useState<ServerState>('waking')
  const [selected, setSelected] = useState(0)
  const [hour, setHour] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [hovered, setHovered] = useState<HoverTarget | null>(null)
  // A departure picked in the Storm Dodger grid; trucks start that much later.
  const [dodgerPick, setDodgerPick] = useState<DodgerPick | null>(null)
  const inflight = useRef<AbortController | null>(null)

  useEffect(() => {
    wakeServer().then((ok) => setServer(ok ? 'ready' : 'unreachable'))
  }, [])

  const submit = useCallback(async (input: PlanInput) => {
    inflight.current?.abort()
    const ctrl = new AbortController()
    inflight.current = ctrl
    setLoading(true)
    setError(null)
    setPlaying(false)
    try {
      const p = await fetchPlan(input, ctrl.signal)
      setPlan(p)
      setSelected(p.recommendation.route)
      setHour(0)
      setHovered(null)
      setDodgerPick(null)
      setServer('ready')
    } catch (e) {
      if ((e as Error).name === 'AbortError') return
      setError(e instanceof ApiError ? e.message : 'Could not reach the planning server. Try again in a moment.')
    } finally {
      if (inflight.current === ctrl) setLoading(false)
    }
  }, [])

  const pickDeparture = useCallback(
    (pick: DodgerPick | null) => {
      setDodgerPick(pick)
      if (pick) {
        setSelected(pick.route)
        setHour(pick.offset_h)
        setPlaying(false)
      } else if (plan) {
        setSelected(plan.recommendation.route)
      }
    },
    [plan],
  )
  const departOffsetH = dodgerPick?.offset_h ?? 0
  const viewPlan = useMemo(() => (plan ? planForDeparture(plan, departOffsetH) : null), [plan, departOffsetH])

  return (
    <div className="app">
      <aside className="panel">
        <header className="brand">
          <h1>
            Storm<span>Pilot</span>
          </h1>
          <p>Weather-aware truck routing. Risk is scored at the hour your truck reaches each checkpoint.</p>
        </header>
        <TripForm loading={loading} onSubmit={submit} />
        {server === 'waking' && !plan && <div className="note">Waking the planning server (free hosting sleeps when idle)…</div>}
        {error && <div className="form-error">{error}</div>}
        {plan && (
          <>
            <section className="recommendation">
              <h2>Recommendation</h2>
              <p>{plan.recommendation.reason}</p>
              {plan.warnings.map((w) => (
                <p key={w} className="warn">
                  {w}
                </p>
              ))}
            </section>
            <RouteCards plan={plan} selected={selected} onSelect={setSelected} />
            <StormDodger plan={plan} pick={dodgerPick} onPick={pickDeparture} />
            <LoadSensitivity plan={plan} />
          </>
        )}
      </aside>
      <main className="stage">
        <MapView
          plan={viewPlan}
          fitRoutes={plan?.routes ?? null}
          selectedRoute={selected}
          hour={hour}
          departOffsetH={departOffsetH}
          hovered={hovered}
          onHover={setHovered}
          onSelectRoute={setSelected}
        />
        <div className="legend" aria-label="Risk legend">
          {LEVELS.map((l) => (
            <span key={l}>
              <i style={{ background: rgb(LEVEL_COLOR[l]) }} />
              {LEVEL_LABEL[l]}
            </span>
          ))}
        </div>
        {loading && (
          <div className="loading-overlay" role="status">
            <div className="spinner" />
            Routing trucks and sampling the forecast…
          </div>
        )}
        {plan && viewPlan && (
          <div className="dock">
            {dodgerPick && (
              <div className="preview-note">
                Previewing departure +{dodgerPick.offset_h} h: trucks start later and checkpoint colours follow this
                departure.{' '}
                <button type="button" className="link" onClick={() => pickDeparture(null)}>
                  Back to requested departure
                </button>
              </div>
            )}
            <TimeSlider
              departureTs={plan.request.departure_ts}
              hours={plan.heatmap.hours}
              value={hour}
              playing={playing}
              onChange={setHour}
              onPlayingChange={setPlaying}
            />
            <RiskStrip
              plan={viewPlan}
              hour={hour}
              departOffsetH={departOffsetH}
              selected={selected}
              hovered={hovered}
              onHover={setHovered}
              onSelect={setSelected}
            />
          </div>
        )}
      </main>
    </div>
  )
}
