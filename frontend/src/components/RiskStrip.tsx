import { memo } from 'react'
import type { Plan } from '../lib/types'
import { LEVEL_LABEL, ROUTE_COLOR, levelColor, rgb } from '../lib/format'
import { mileAt } from '../lib/timeline'
import type { HoverTarget } from './MapView'

interface Props {
  plan: Plan
  hour: number
  departOffsetH: number
  selected: number
  hovered: HoverTarget | null
  onHover: (target: HoverTarget | null) => void
  onSelect: (route: number) => void
}

/** Segments are static per plan, so this part only re-renders on hover. */
const StripBars = memo(function StripBars({
  plan,
  hovered,
  onHover,
}: Pick<Props, 'plan' | 'hovered' | 'onHover'>) {
  const longest = Math.max(...plan.routes.map((r) => r.summary.distance_mi))
  return (
    <>
      {plan.routes.map((r, ri) => (
        <div key={ri} className="strip-track" style={{ width: `${(r.summary.distance_mi / longest) * 100}%` }}>
          {r.checkpoints.map((c, ci) => (
            <span
              key={ci}
              className={hovered?.route === ri && hovered.index === ci ? 'hover' : ''}
              style={{ flexGrow: c.covers_mi, background: rgb(levelColor(c.level)) }}
              onMouseEnter={() => onHover({ route: ri, index: ci })}
              onMouseLeave={() => onHover(null)}
              title={`${r.name} · mile ${Math.round(c.mile)} · ${c.level ? LEVEL_LABEL[c.level] : 'No forecast'}`}
            />
          ))}
        </div>
      ))}
    </>
  )
})

/**
 * Risk along each route by distance, with each truck's position at the
 * slider time. Hovering a segment highlights the checkpoint on the map.
 */
export function RiskStrip({ plan, hour, departOffsetH, selected, hovered, onHover, onSelect }: Props) {
  const longest = Math.max(...plan.routes.map((r) => r.summary.distance_mi))
  const driveH = hour - departOffsetH
  return (
    <div className="risk-strip">
      <div className="strip-labels">
        {plan.routes.map((r, ri) => {
          const mile = mileAt(r, driveH)
          const status = driveH < 0 ? 'waiting' : mile >= r.summary.distance_mi - 0.01 ? 'arrived' : `mile ${Math.round(mile)}`
          return (
            <button
              type="button"
              key={ri}
              className={`strip-label ${ri === selected ? 'on' : ''}`}
              onClick={() => onSelect(ri)}
            >
              <i style={{ background: rgb(ROUTE_COLOR[ri]) }} />
              {r.name.replace('Route ', '')}
              <span className="muted">{status}</span>
            </button>
          )
        })}
      </div>
      <div className="strip-body">
        <StripBars plan={plan} hovered={hovered} onHover={onHover} />
        {plan.routes.map((r, ri) => {
          const left = (mileAt(r, driveH) / longest) * 100
          return (
            <div
              key={ri}
              className="strip-truck"
              style={{ left: `${left}%`, top: `${ri * 22 + 2}px`, background: rgb(ROUTE_COLOR[ri]) }}
              aria-hidden
            />
          )
        })}
      </div>
    </div>
  )
}
