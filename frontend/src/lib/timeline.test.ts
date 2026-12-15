import { describe, expect, it } from 'vitest'
import { blendFrames, mileAt, planForDeparture, positionAt } from './timeline'
import type { Plan, PlanRoute } from './types'

const route = {
  name: 'Route A',
  path: [
    [0, 0],
    [1, 0],
    [2, 0],
  ],
  path_drive_h: [0, 1, 3],
  checkpoints: [
    { mile: 0, drive_h: 0, eta_ts: 0, level: 'LOW' },
    { mile: 50, drive_h: 1, eta_ts: 3600, level: 'LOW' },
    { mile: 100, drive_h: 3, eta_ts: 10800, level: 'LOW' },
  ],
  summary: { distance_mi: 100 },
} as unknown as PlanRoute

describe('positionAt', () => {
  it('interpolates by drive time, not distance', () => {
    expect(positionAt(route, 0.5).pos).toEqual([0.5, 0])
    expect(positionAt(route, 2).pos).toEqual([1.5, 0]) // second leg is slower
  })
  it('clamps before departure and after arrival', () => {
    expect(positionAt(route, -2).pos).toEqual([0, 0])
    expect(positionAt(route, 10).pos).toEqual([2, 0])
  })
  it('reports heading', () => {
    expect(positionAt(route, 0.5).bearing).toBeCloseTo(90)
  })
})

describe('mileAt', () => {
  it('follows the checkpoint timetable', () => {
    expect(mileAt(route, 0.5)).toBe(25)
    expect(mileAt(route, 2)).toBe(75)
    expect(mileAt(route, 99)).toBe(100)
    expect(mileAt(route, -1)).toBe(0)
  })
})

describe('blendFrames', () => {
  const frames = [
    [0, 2, -1],
    [2, 4, 3],
  ]
  it('blends neighbouring hours', () => {
    expect(Array.from(blendFrames(frames, 0.5))).toEqual([1, 3, 1.5])
  })
  it('treats missing forecast as calm and clamps the hour', () => {
    expect(Array.from(blendFrames(frames, 0))).toEqual([0, 2, 0])
    expect(Array.from(blendFrames(frames, 9))).toEqual([2, 4, 3])
  })
  it('reuses the output buffer', () => {
    const buf = new Float32Array(3)
    expect(blendFrames(frames, 1, buf)).toBe(buf)
  })
})

describe('planForDeparture', () => {
  const plan = {
    routes: [route],
    dodger: { grid: [[{ levels: [0, 0, 0] }, { levels: [3, -1, 1] }]] },
  } as unknown as Plan
  it('returns the plan unchanged for the requested departure', () => {
    expect(planForDeparture(plan, 0)).toBe(plan)
  })
  it('recolours checkpoints and shifts ETAs for a later departure', () => {
    const cps = planForDeparture(plan, 1).routes[0].checkpoints
    expect(cps.map((c) => c.level)).toEqual(['SEVERE', null, 'MODERATE'])
    expect(cps[1].eta_ts).toBe(3600 + 3600)
    expect(cps[0].wind_mph).toBeNull()
  })
})
