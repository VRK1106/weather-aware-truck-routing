import type { Plan, PlanRoute } from './types'
import { LEVELS } from './format'

/** Index of the last element <= x in a sorted array (binary search). */
function lowerIndex(sorted: number[], x: number): number {
  let lo = 0
  let hi = sorted.length - 1
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1
    if (sorted[mid] <= x) lo = mid
    else hi = mid - 1
  }
  return lo
}

/**
 * Where a truck is after driving for `driveH` hours: position plus the
 * heading in degrees. Clamps to the origin before departure and to the
 * destination after arrival.
 */
export function positionAt(route: PlanRoute, driveH: number): { pos: [number, number]; bearing: number } {
  const t = route.path_drive_h
  const p = route.path
  if (driveH <= t[0]) return { pos: p[0], bearing: bearing(p[0], p[1] ?? p[0]) }
  const last = t.length - 1
  if (driveH >= t[last]) return { pos: p[last], bearing: bearing(p[last - 1] ?? p[last], p[last]) }
  const i = lowerIndex(t, driveH)
  const span = t[i + 1] - t[i]
  const f = span > 0 ? (driveH - t[i]) / span : 0
  const pos: [number, number] = [p[i][0] + (p[i + 1][0] - p[i][0]) * f, p[i][1] + (p[i + 1][1] - p[i][1]) * f]
  return { pos, bearing: bearing(p[i], p[i + 1]) }
}

/** Miles driven after `driveH` hours, using the checkpoints as a timetable. */
export function mileAt(route: PlanRoute, driveH: number): number {
  const cps = route.checkpoints
  if (driveH <= 0) return 0
  const last = cps[cps.length - 1]
  if (driveH >= last.drive_h) return last.mile
  const i = lowerIndex(
    cps.map((c) => c.drive_h),
    driveH,
  )
  const a = cps[i]
  const b = cps[i + 1]
  const f = b.drive_h > a.drive_h ? (driveH - a.drive_h) / (b.drive_h - a.drive_h) : 0
  return a.mile + (b.mile - a.mile) * f
}

function bearing(a: [number, number], b: [number, number]): number {
  const toRad = Math.PI / 180
  const dLon = (b[0] - a[0]) * toRad
  const y = Math.sin(dLon) * Math.cos(b[1] * toRad)
  const x = Math.cos(a[1] * toRad) * Math.sin(b[1] * toRad) - Math.sin(a[1] * toRad) * Math.cos(b[1] * toRad) * Math.cos(dLon)
  return (Math.atan2(y, x) / toRad + 360) % 360
}

/**
 * Heatmap weights at a fractional hour, blending the two neighbouring
 * hourly frames so the slider moves smoothly between forecast hours.
 * Cells with no forecast (-1) count as calm.
 */
export function blendFrames(frames: number[][], hour: number, out?: Float32Array): Float32Array {
  const h0 = Math.max(0, Math.min(frames.length - 1, Math.floor(hour)))
  const h1 = Math.min(frames.length - 1, h0 + 1)
  const f = Math.min(1, Math.max(0, hour - h0))
  const a = frames[h0]
  const b = frames[h1]
  const res = out && out.length === a.length ? out : new Float32Array(a.length)
  for (let i = 0; i < a.length; i++) {
    const va = Math.max(0, a[i])
    const vb = Math.max(0, b[i])
    res[i] = va + (vb - va) * f
  }
  return res
}

/**
 * The plan as seen when leaving `offsetH` hours later: each checkpoint's
 * level comes from the Storm Dodger grid and its ETA shifts. Weather
 * readings are only sent for the requested departure, so they are cleared
 * here rather than shown for the wrong hour.
 */
export function planForDeparture(plan: Plan, offsetH: number): Plan {
  if (!offsetH) return plan
  return {
    ...plan,
    routes: plan.routes.map((r, ri) => {
      const levels = plan.dodger.grid[ri][offsetH].levels
      return {
        ...r,
        checkpoints: r.checkpoints.map((c, ci) => ({
          ...c,
          eta_ts: c.eta_ts + offsetH * 3600,
          level: levels[ci] >= 0 ? LEVELS[levels[ci]] : null,
          index: null,
          drivers: [],
          load_override: false,
          wind_mph: null,
          gust_mph: null,
          rain_in_hr: null,
          snow_in_hr: null,
        })),
      }
    }),
  }
}
