import { useEffect, useRef } from 'react'
import { fmtTime } from '../lib/format'

interface Props {
  departureTs: number
  hours: number
  value: number
  playing: boolean
  onChange: (hour: number) => void
  onPlayingChange: (playing: boolean) => void
}

const PLAY_HOURS_PER_SECOND = 3

/** 0-48 h forecast slider with play/pause. Drives the heatmap and trucks. */
export function TimeSlider({ departureTs, hours, value, playing, onChange, onPlayingChange }: Props) {
  const valueRef = useRef(value)
  useEffect(() => {
    valueRef.current = value
  }, [value])

  useEffect(() => {
    if (!playing) return
    let raf = 0
    let last = performance.now()
    const tick = (now: number) => {
      const next = valueRef.current + ((now - last) / 1000) * PLAY_HOURS_PER_SECOND
      last = now
      if (next >= hours) {
        onChange(hours)
        onPlayingChange(false)
        return
      }
      onChange(next)
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [playing, hours, onChange, onPlayingChange])

  return (
    <div className="time-slider">
      <button
        type="button"
        className="play"
        aria-label={playing ? 'Pause' : 'Play forecast'}
        onClick={() => {
          if (!playing && value >= hours) onChange(0)
          onPlayingChange(!playing)
        }}
      >
        {playing ? '❚❚' : '▶'}
      </button>
      <div className="slider-body">
        <input
          type="range"
          min={0}
          max={hours}
          step={0.25}
          value={value}
          aria-label="Hours after departure"
          onChange={(e) => {
            onPlayingChange(false)
            onChange(Number(e.target.value))
          }}
        />
        <div className="slider-ticks" aria-hidden>
          {[0, 12, 24, 36, 48].map((h) => (
            <span key={h} style={{ left: `${(h / hours) * 100}%` }}>
              +{h}h
            </span>
          ))}
        </div>
      </div>
      <div className="slider-readout">
        <strong>+{value.toFixed(value % 1 ? 1 : 0)} h</strong>
        <span className="muted">{fmtTime(departureTs + value * 3600)}</span>
      </div>
    </div>
  )
}
