import type { Level, RoutePeaks } from './types'

export const LEVELS: Level[] = ['LOW', 'MODERATE', 'HIGH', 'SEVERE', 'NO_TRAVEL']

export const LEVEL_LABEL: Record<Level, string> = {
  LOW: 'Low',
  MODERATE: 'Moderate',
  HIGH: 'High',
  SEVERE: 'Severe',
  NO_TRAVEL: 'No Travel',
}

// One colour per risk level, used by the map, strip, grid and legend.
export const LEVEL_COLOR: Record<Level, [number, number, number]> = {
  LOW: [61, 220, 151],
  MODERATE: [245, 197, 66],
  HIGH: [255, 140, 50],
  SEVERE: [235, 64, 64],
  NO_TRAVEL: [178, 80, 255],
}

export const UNKNOWN_COLOR: [number, number, number] = [110, 120, 130]

// Route colours stay clear of the risk palette (green-yellow-orange-red-purple).
export const ROUTE_COLOR: [number, number, number][] = [
  [77, 166, 255],
  [236, 240, 245],
  [255, 111, 181],
]

export const rgb = (c: [number, number, number], a = 1) => `rgba(${c[0]},${c[1]},${c[2]},${a})`

export const levelColor = (level: Level | null) => (level ? LEVEL_COLOR[level] : UNKNOWN_COLOR)

export function fmtHours(h: number): string {
  const total = Math.round(h * 60)
  const hh = Math.floor(total / 60)
  const mm = total % 60
  return hh ? `${hh} h ${String(mm).padStart(2, '0')} m` : `${mm} m`
}

export function fmtTime(ts: number): string {
  return new Date(ts * 1000).toLocaleString(undefined, {
    weekday: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export const fmtMi = (mi: number) => `${mi.toLocaleString(undefined, { maximumFractionDigits: mi < 10 ? 1 : 0 })} mi`

export const routeLetter = (i: number) => String.fromCharCode(65 + i)

/**
 * Short text for a route's worst weather, e.g. "peak wind 31 mph (gusts 44)
 * · rain 0.12 in/hr". Rain and snow appear only when the route has any.
 */
export function fmtPeaks(p: RoutePeaks): string {
  const parts: string[] = []
  if (p.wind_mph) parts.push(`peak wind ${Math.round(p.wind_mph.value)} mph${p.gust_mph ? ` (gusts ${Math.round(p.gust_mph.value)})` : ''}`)
  if (p.rain_in_hr && p.rain_in_hr.value >= 0.01) parts.push(`rain ${p.rain_in_hr.value.toFixed(2)} in/hr`)
  if (p.snow_in_hr && p.snow_in_hr.value >= 0.01) parts.push(`snow ${p.snow_in_hr.value.toFixed(2)} in/hr`)
  return parts.length ? parts.join(' · ') : 'no forecast'
}
