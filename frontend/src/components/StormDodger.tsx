import { memo } from 'react'
import type { DodgerCell, Plan } from '../lib/types'
import { LEVEL_COLOR, LEVEL_LABEL, ROUTE_COLOR, fmtHours, fmtTime, rgb, routeLetter } from '../lib/format'

export interface DodgerPick {
  route: number
  offset_h: number
}

interface Props {
  plan: Plan
  pick: DodgerPick | null
  onPick: (pick: DodgerPick | null) => void
}

function cellTitle(plan: Plan, ri: number, c: DodgerCell): string {
  const dep = fmtTime(plan.request.departure_ts + c.offset_h * 3600)
  return [
    `${plan.routes[ri].name}, leave ${dep} (+${c.offset_h} h)`,
    `Worst: ${LEVEL_LABEL[c.max_level]}`,
    `No Travel ${c.no_travel_mi} mi · Severe ${c.severe_mi} mi · High ${c.high_mi} mi`,
    `Average risk ${c.avg_risk.toFixed(2)} · arrive in ${fmtHours(c.arrival_h)}`,
  ].join('\n')
}

/**
 * Storm Dodger: every route x every departure hour in the next 24 h,
 * ranked with the same rules as the route recommendation. Clicking a cell
 * previews that departure: the trucks on the map start later.
 */
function StormDodgerPanel({ plan, pick, onPick }: Props) {
  const { grid, best, reason, hours } = plan.dodger
  const shown = pick ?? best
  const cell = grid[shown.route][shown.offset_h]
  return (
    <section className="dodger">
      <h2>Storm Dodger · best departure</h2>
      <p className="dodger-reason">{reason}</p>
      <div className="dodger-grid" role="grid" aria-label="Risk by route and departure hour">
        <div className="dodger-hours" aria-hidden>
          {Array.from({ length: hours }, (_, h) => (
            <span key={h}>{h % 6 === 0 ? `+${h}h` : ''}</span>
          ))}
        </div>
        {grid.map((row, ri) => (
          <div className="dodger-row" role="row" key={ri}>
            <span className="dodger-route" style={{ color: rgb(ROUTE_COLOR[ri]) }}>
              {routeLetter(ri)}
            </span>
            {row.map((c) => {
              const isBest = best.route === ri && best.offset_h === c.offset_h
              const isPick = pick?.route === ri && pick.offset_h === c.offset_h
              return (
                <button
                  type="button"
                  role="gridcell"
                  key={c.offset_h}
                  className={`dodger-cell ${isBest ? 'best' : ''} ${isPick ? 'pick' : ''}`}
                  style={{ background: rgb(LEVEL_COLOR[c.max_level], c.unknown_mi > 0 ? 0.35 : 0.9) }}
                  title={cellTitle(plan, ri, c)}
                  aria-label={cellTitle(plan, ri, c)}
                  onClick={() => onPick(isPick ? null : { route: ri, offset_h: c.offset_h })}
                >
                  {isBest ? '★' : ''}
                </button>
              )
            })}
          </div>
        ))}
      </div>
      <div className="dodger-detail">
        <strong>
          {plan.routes[shown.route].name}, leave {shown.offset_h ? `+${shown.offset_h} h` : 'now'}
        </strong>
        <span>
          Severe {cell.severe_mi} mi · High {cell.high_mi} mi
          {cell.no_travel_mi > 0 ? ` · No Travel ${cell.no_travel_mi} mi` : ''} · arrive {fmtTime(plan.request.departure_ts + cell.arrival_h * 3600)}
        </span>
        {pick ? (
          <button type="button" className="link" onClick={() => onPick(null)}>
            Back to the requested departure
          </button>
        ) : (
          <span className="muted">Click a cell to watch that departure on the map.</span>
        )}
      </div>
    </section>
  )
}

// Re-renders only when the plan or selection changes, not on every slider frame.
export const StormDodger = memo(StormDodgerPanel)
