import { memo } from 'react'
import type { Plan } from '../lib/types'
import { LEVELS, LEVEL_COLOR, LEVEL_LABEL, ROUTE_COLOR, fmtHours, fmtMi, fmtPeaks, rgb } from '../lib/format'

interface Props {
  plan: Plan
  selected: number
  onSelect: (route: number) => void
}

function RouteCardsPanel({ plan, selected, onSelect }: Props) {
  const best = plan.recommendation.route
  return (
    <div className="route-cards">
      {plan.recommendation.ranking.map((i, rank) => {
        const r = plan.routes[i]
        const s = r.summary
        return (
          <button
            key={i}
            type="button"
            className={`route-card ${i === selected ? 'selected' : ''}`}
            style={{ borderColor: i === selected ? rgb(ROUTE_COLOR[i]) : undefined }}
            onClick={() => onSelect(i)}
            aria-pressed={i === selected}
          >
            <div className="route-card-head">
              <span className="swatch" style={{ background: rgb(ROUTE_COLOR[i]) }} />
              <strong>{r.name}</strong>
              {i === best ? <span className="badge best">Recommended</span> : <span className="badge">#{rank + 1}</span>}
              {s.no_travel_mi > 0 && <span className="badge danger">No Travel</span>}
            </div>
            <div className="route-card-stats">
              <span>{fmtMi(s.distance_mi)}</span>
              <span>{fmtHours(s.duration_h)}</span>
              <span title="Distance-weighted average on a 0 (Low) to 4 (No Travel) scale">avg risk {s.avg_risk.toFixed(2)}</span>
            </div>
            <div className="level-bar" aria-label="Miles by risk level">
              {LEVELS.map((lvl) =>
                s.miles_by_level[lvl] > 0 ? (
                  <span
                    key={lvl}
                    title={`${LEVEL_LABEL[lvl]}: ${fmtMi(s.miles_by_level[lvl])}`}
                    style={{ flexGrow: s.miles_by_level[lvl], background: rgb(LEVEL_COLOR[lvl]) }}
                  />
                ) : null,
              )}
              {s.unknown_mi > 0 && <span title={`No forecast: ${fmtMi(s.unknown_mi)}`} className="unknown" style={{ flexGrow: s.unknown_mi }} />}
            </div>
            <div className="route-card-risk">
              <span className={s.severe_mi ? 'hot' : ''}>Severe {fmtMi(s.severe_mi)}</span>
              <span className={s.high_mi ? 'warm' : ''}>High {fmtMi(s.high_mi)}</span>
              <span className={s.moderate_mi ? 'mild' : ''}>Moderate {fmtMi(s.moderate_mi)}</span>
              {s.no_travel_mi > 0 && <span className="danger-text">No Travel {fmtMi(s.no_travel_mi)}</span>}
            </div>
            <div className="route-card-peaks" title="Worst forecast reading at any checkpoint, at the truck's arrival time">
              {fmtPeaks(r.peaks)}
            </div>
          </button>
        )
      })}
    </div>
  )
}

// Re-renders only when the plan or selection changes, not on every slider frame.
export const RouteCards = memo(RouteCardsPanel)
