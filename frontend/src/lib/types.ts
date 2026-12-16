// Shapes of the Django /api/plan response. Kept in one place so the
// components and the backend contract stay in sync.

export type Level = 'LOW' | 'MODERATE' | 'HIGH' | 'SEVERE' | 'NO_TRAVEL'

export interface Place {
  lat: number
  lon: number
  label: string
}

export interface RouteSummary {
  distance_mi: number
  duration_h: number
  miles_by_level: Record<Level, number>
  no_travel_mi: number
  severe_mi: number
  high_mi: number
  moderate_mi: number
  unknown_mi: number
  avg_risk: number
  max_level: Level
}

/** Worst reading of one weather factor along a route and the mile it occurs at. */
export type Peak = { value: number; mile: number } | null

export interface RoutePeaks {
  wind_mph: Peak
  gust_mph: Peak
  rain_in_hr: Peak
  snow_in_hr: Peak
}

export interface Checkpoint {
  mile: number
  lat: number
  lon: number
  eta_ts: number
  drive_h: number
  covers_mi: number
  level: Level | null
  index: number | null
  drivers: string[]
  load_override: boolean
  wind_mph: number | null
  gust_mph: number | null
  rain_in_hr: number | null
  snow_in_hr: number | null
}

export interface PlanRoute {
  name: string
  source: 'primary' | 'alternate' | 'detour'
  summary: RouteSummary
  peaks: RoutePeaks
  path: [number, number][] // [lon, lat]
  path_drive_h: number[] // drive hours at each path vertex
  checkpoints: Checkpoint[]
}

export interface DodgerCell {
  offset_h: number
  arrival_h: number
  no_travel_mi: number
  severe_mi: number
  high_mi: number
  unknown_mi: number
  avg_risk: number
  max_level: Level
  levels: number[] // per checkpoint: 0 Low .. 4 No Travel, -1 no forecast
}

export interface LoadBracket {
  label: string
  current: boolean
  recommended: number
  routes: { no_travel_mi: number; severe_mi: number; high_mi: number; max_level: Level }[]
}

export interface Plan {
  request: {
    origin: Place
    destination: Place
    departure_ts: number
    weight_lb: number
    interval_mi: number
  }
  routes: PlanRoute[]
  recommendation: { route: number; ranking: number[]; reason: string }
  dodger: { hours: number; best: { route: number; offset_h: number }; reason: string; grid: DodgerCell[][] }
  load_sensitivity: LoadBracket[]
  heatmap: { cell_deg: number; cells: [number, number][]; hours: number; frames: number[][] }
  warnings: string[]
}

export interface PlanInput {
  origin: Place
  destination: Place
  departure: string // ISO 8601
  weight_lb: number
  interval_mi: 10 | 25 | 50
}
