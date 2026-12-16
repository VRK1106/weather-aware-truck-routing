import { describe, expect, it } from 'vitest'
import { fmtPeaks } from './format'

describe('fmtPeaks', () => {
  it('shows wind with gusts and hides dry rain and snow', () => {
    const p = { wind_mph: { value: 31.4, mile: 240 }, gust_mph: { value: 44.2, mile: 240 }, rain_in_hr: { value: 0, mile: 0 }, snow_in_hr: { value: 0.004, mile: 3 } }
    expect(fmtPeaks(p)).toBe('peak wind 31 mph (gusts 44)')
  })
  it('adds rain and snow when present', () => {
    const p = { wind_mph: { value: 12, mile: 0 }, gust_mph: null, rain_in_hr: { value: 0.123, mile: 9 }, snow_in_hr: { value: 0.5, mile: 9 } }
    expect(fmtPeaks(p)).toBe('peak wind 12 mph · rain 0.12 in/hr · snow 0.50 in/hr')
  })
  it('handles a route with no forecast', () => {
    expect(fmtPeaks({ wind_mph: null, gust_mph: null, rain_in_hr: null, snow_in_hr: null })).toBe('no forecast')
  })
})
