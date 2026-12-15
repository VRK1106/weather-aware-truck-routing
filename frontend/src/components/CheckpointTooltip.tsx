import type { Checkpoint } from '../lib/types'
import { LEVEL_LABEL, fmtHours, fmtTime, levelColor, rgb } from '../lib/format'

interface Props {
  checkpoint: Checkpoint
  routeName: string
  x: number
  y: number
}

export function CheckpointTooltip({ checkpoint: c, routeName, x, y }: Props) {
  return (
    <div className="tooltip" style={{ left: x + 14, top: y + 14 }}>
      <div className="tooltip-head">
        <span className="dot" style={{ background: rgb(levelColor(c.level)) }} />
        <strong>{c.level ? LEVEL_LABEL[c.level] : 'No forecast'}</strong>
        <span className="muted">
          {routeName} · mile {Math.round(c.mile)}
        </span>
      </div>
      <div className="tooltip-row">
        ETA {fmtTime(c.eta_ts)} <span className="muted">(+{fmtHours(c.drive_h)})</span>
      </div>
      {c.wind_mph !== null && (
        <div className="tooltip-grid">
          <span>Wind</span>
          <span>
            {c.wind_mph} mph <span className="muted">gusts {c.gust_mph}</span>
          </span>
          <span>Rain</span>
          <span>{c.rain_in_hr?.toFixed(2)} in/hr</span>
          <span>Snow</span>
          <span>{c.snow_in_hr?.toFixed(2)} in/hr</span>
        </div>
      )}
      {c.drivers.length > 0 && <div className="tooltip-row muted">Driven by {c.drivers.join(' + ')}</div>}
      {c.load_override && <div className="tooltip-row warn">Raised by the load-weight rule</div>}
    </div>
  )
}
