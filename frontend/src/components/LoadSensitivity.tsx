import { memo } from 'react'
import type { Plan } from '../lib/types'
import { LEVEL_LABEL, ROUTE_COLOR, levelColor, rgb, routeLetter } from '../lib/format'

/**
 * The load rules only change at 30,000 and 40,000 lb, so three brackets
 * describe every possible weight. Shows how the answer would change if
 * the truck were lighter or heavier.
 */
function LoadSensitivityPanel({ plan }: { plan: Plan }) {
  return (
    <section className="load">
      <h2>Load what-if</h2>
      <table>
        <thead>
          <tr>
            <th>Load</th>
            {plan.routes.map((_, i) => (
              <th key={i} style={{ color: rgb(ROUTE_COLOR[i]) }}>
                {routeLetter(i)}
              </th>
            ))}
            <th>Pick</th>
          </tr>
        </thead>
        <tbody>
          {plan.load_sensitivity.map((b) => (
            <tr key={b.label} className={b.current ? 'current' : ''}>
              <td>
                {b.label}
                {b.current && <span className="you">your load</span>}
              </td>
              {b.routes.map((r, i) => (
                <td key={i} title={`Severe ${r.severe_mi} mi, High ${r.high_mi} mi, No Travel ${r.no_travel_mi} mi`}>
                  <span className="dot" style={{ background: rgb(levelColor(r.max_level)) }} />
                  {LEVEL_LABEL[r.max_level]}
                </td>
              ))}
              <td className="pick">{routeLetter(b.recommended)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted small">Worst level on each route at the requested departure.</p>
    </section>
  )
}

// Re-renders only when the plan or selection changes, not on every slider frame.
export const LoadSensitivity = memo(LoadSensitivityPanel)
