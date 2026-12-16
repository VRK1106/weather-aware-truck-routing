import { useEffect, useMemo, useRef, useState } from 'react'
import Map, { useControl, type MapRef } from 'react-map-gl/maplibre'
import { MapboxOverlay, type MapboxOverlayProps } from '@deck.gl/mapbox'
import { IconLayer, PathLayer, ScatterplotLayer, TextLayer } from '@deck.gl/layers'
import { HeatmapLayer } from '@deck.gl/aggregation-layers'
import type { PickingInfo } from '@deck.gl/core'
import type { Checkpoint, Plan } from '../lib/types'
import { LEVEL_COLOR, ROUTE_COLOR, fmtHours, fmtPeaks, fmtTime, levelColor, routeLetter } from '../lib/format'
import { blendFrames, positionAt } from '../lib/timeline'
import { CheckpointTooltip } from './CheckpointTooltip'

// Free vector basemap, no API key needed.
const MAP_STYLE = 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json'
const INITIAL_VIEW = { longitude: -98.5, latitude: 39.5, zoom: 3.6 }

// Heatmap colours along the 0-4 risk index. Low risk is mostly
// transparent so calm weather does not hide the basemap.
const HEAT_RANGE: [number, number, number, number][] = [
  [...LEVEL_COLOR.LOW, 25] as [number, number, number, number],
  [...LEVEL_COLOR.LOW, 90] as [number, number, number, number],
  [...LEVEL_COLOR.MODERATE, 170] as [number, number, number, number],
  [...LEVEL_COLOR.HIGH, 200] as [number, number, number, number],
  [...LEVEL_COLOR.SEVERE, 215] as [number, number, number, number],
  [...LEVEL_COLOR.NO_TRAVEL, 230] as [number, number, number, number],
]

// A simple arrow, tinted per route by deck.gl (mask mode).
const TRUCK_ICON = {
  url:
    'data:image/svg+xml;utf8,' +
    encodeURIComponent(
      '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64"><path d="M32 4 L54 56 L32 44 L10 56 Z" fill="white"/></svg>',
    ),
  width: 64,
  height: 64,
  anchorY: 32,
  mask: true,
}

function DeckOverlay(props: MapboxOverlayProps) {
  const overlay = useControl<MapboxOverlay>(() => new MapboxOverlay(props))
  overlay.setProps(props)
  return null
}

export interface HoverTarget {
  route: number
  index: number
}

interface Props {
  plan: Plan | null
  fitRoutes: Plan['routes'] | null
  selectedRoute: number
  hour: number
  departOffsetH: number
  hovered: HoverTarget | null
  onHover: (target: HoverTarget | null) => void
  onSelectRoute: (route: number) => void
}

export function MapView({ plan, fitRoutes, selectedRoute, hour, departOffsetH, hovered, onHover, onSelectRoute }: Props) {
  const mapRef = useRef<MapRef>(null)
  const [zoom, setZoom] = useState(INITIAL_VIEW.zoom)
  const [pointer, setPointer] = useState<{ x: number; y: number } | null>(null)

  // Fit the map to the routes whenever a new trip arrives. fitRoutes is the
  // unpreviewed route list, so a departure preview does not refit.
  useEffect(() => {
    if (!fitRoutes || !mapRef.current) return
    let minX = 180, minY = 90, maxX = -180, maxY = -90
    for (const r of fitRoutes) {
      for (const [x, y] of r.path) {
        if (x < minX) minX = x
        if (y < minY) minY = y
        if (x > maxX) maxX = x
        if (y > maxY) maxY = y
      }
    }
    mapRef.current.fitBounds(
      [
        [minX, minY],
        [maxX, maxY],
      ],
      { padding: { top: 70, bottom: 70, left: 70, right: 70 }, duration: 900 },
    )
  }, [fitRoutes])

  // Static layers: rebuilt only when the plan, selection or hover changes.
  const staticLayers = useMemo(() => {
    if (!plan) return []
    const order = plan.routes.map((_, i) => i).sort((a, b) => (a === selectedRoute ? 1 : b === selectedRoute ? -1 : 0))
    const paths = new PathLayer({
      id: 'routes',
      data: order,
      getPath: (i: number) => plan.routes[i].path,
      getColor: (i: number) => [...ROUTE_COLOR[i], i === selectedRoute ? 255 : 120] as [number, number, number, number],
      getWidth: (i: number) => (i === selectedRoute ? 6 : 3.5),
      widthUnits: 'pixels',
      capRounded: true,
      jointRounded: true,
      pickable: true,
      onClick: (info: PickingInfo<number>) => info.object !== undefined && onSelectRoute(info.object),
      updateTriggers: { getColor: selectedRoute, getWidth: selectedRoute },
    })

    const cps = plan.routes.flatMap((r, ri) => r.checkpoints.map((c, ci) => ({ c, ri, ci })))
    const checkpoints = new ScatterplotLayer<{ c: Checkpoint; ri: number; ci: number }>({
      id: 'checkpoints',
      data: cps,
      getPosition: (d) => [d.c.lon, d.c.lat],
      getFillColor: (d) => [...levelColor(d.c.level), d.ri === selectedRoute ? 255 : 150] as [number, number, number, number],
      getLineColor: [10, 18, 24, 255],
      getRadius: (d) => (hovered && hovered.route === d.ri && hovered.index === d.ci ? 9 : d.ri === selectedRoute ? 5.5 : 3.5),
      radiusUnits: 'pixels',
      stroked: true,
      lineWidthMinPixels: 1.5,
      pickable: true,
      onHover: (info) => {
        onHover(info.object ? { route: info.object.ri, index: info.object.ci } : null)
        setPointer(info.object ? { x: info.x, y: info.y } : null)
      },
      updateTriggers: { getFillColor: selectedRoute, getRadius: [selectedRoute, hovered?.route, hovered?.index] },
    })

    const { origin, destination } = plan.request
    const ends = new ScatterplotLayer({
      id: 'ends',
      data: [
        { p: [origin.lon, origin.lat], c: [255, 255, 255] },
        { p: [destination.lon, destination.lat], c: [20, 20, 20] },
      ],
      getPosition: (d: { p: [number, number] }) => d.p,
      getFillColor: (d: { c: [number, number, number] }) => d.c,
      getLineColor: [255, 255, 255],
      getRadius: 8,
      radiusUnits: 'pixels',
      stroked: true,
      lineWidthMinPixels: 2.5,
    })
    // Route summaries on the map, spread along the routes so they do not stack.
    const summaries = plan.routes.map((r, i) => {
      const cp = r.checkpoints[Math.floor((r.checkpoints.length - 1) * (0.3 + 0.2 * i))]
      const s = r.summary
      const risk =
        (s.no_travel_mi > 0 ? `No Travel ${Math.round(s.no_travel_mi)} mi · ` : '') +
        `Severe ${Math.round(s.severe_mi)} · High ${Math.round(s.high_mi)} · Moderate ${Math.round(s.moderate_mi)} mi`
      const arrive = fmtTime(r.checkpoints[r.checkpoints.length - 1].eta_ts)
      return {
        i,
        pos: [cp.lon, cp.lat] as [number, number],
        text: `${r.name}${i === plan.recommendation.route ? ' ★' : ''}\n${Math.round(s.distance_mi)} mi · ${fmtHours(s.duration_h)} · arrive ${arrive}\n${risk}\n${fmtPeaks(r.peaks)}`,
      }
    })
    const labels = new TextLayer<(typeof summaries)[number]>({
      id: 'route-summaries',
      data: summaries,
      getPosition: (d) => d.pos,
      getText: (d) => d.text,
      getSize: (d) => (d.i === selectedRoute ? 13 : 11.5),
      getColor: (d) => [...ROUTE_COLOR[d.i], d.i === selectedRoute ? 255 : 200] as [number, number, number, number],
      // Alternate above/below the line so labels of nearby routes do not stack.
      getPixelOffset: (d) => [0, d.i % 2 ? 30 : -30],
      getTextAnchor: 'middle',
      getAlignmentBaseline: (d) => (d.i % 2 ? 'top' : 'bottom'),
      background: true,
      getBackgroundColor: [11, 20, 27, 225],
      backgroundPadding: [7, 5],
      getBorderColor: (d) => [...ROUTE_COLOR[d.i], d.i === selectedRoute ? 255 : 90] as [number, number, number, number],
      getBorderWidth: 1,
      lineHeight: 1.35,
      fontFamily: 'Inter, system-ui, sans-serif',
      characterSet: 'auto',
      pickable: true,
      onClick: (info: PickingInfo<(typeof summaries)[number]>) => info.object && onSelectRoute(info.object.i),
      updateTriggers: { getSize: selectedRoute, getColor: selectedRoute, getBorderColor: selectedRoute },
    })
    return [paths, checkpoints, ends, labels]
  }, [plan, selectedRoute, hovered, onHover, onSelectRoute])

  // Time-dependent layers: the heatmap and the moving trucks. The forecast
  // frames are already in memory, so each slider tick only recomputes a few
  // hundred weights and three positions; nothing is fetched.
  const timeLayers = useMemo(() => {
    if (!plan) return []
    const { cells, frames, cell_deg } = plan.heatmap
    const weights = blendFrames(frames, hour)
    // Keep the blur about one grid cell wide at every zoom level.
    const pxPerDeg = (512 * 2 ** zoom) / 360
    const radius = Math.max(14, Math.min(220, cell_deg * pxPerDeg * 2.2))

    const heat = new HeatmapLayer<number>({
      id: 'weather-heat',
      data: cells.map((_, i) => i),
      getPosition: (i) => cells[i],
      getWeight: (i) => weights[i],
      aggregation: 'MEAN',
      colorDomain: [0, 4],
      colorRange: HEAT_RANGE,
      radiusPixels: radius,
      intensity: 1,
      threshold: 0.01,
      updateTriggers: { getWeight: hour },
    })

    const driveH = hour - departOffsetH
    const trucks = plan.routes.map((r, i) => ({ i, ...positionAt(r, driveH) }))
    const truckIcons = new IconLayer<(typeof trucks)[number]>({
      id: 'trucks',
      data: trucks,
      getIcon: () => TRUCK_ICON,
      getPosition: (d) => d.pos,
      getAngle: (d) => -d.bearing,
      getSize: (d) => (d.i === selectedRoute ? 30 : 22),
      getColor: (d) => ROUTE_COLOR[d.i],
      sizeUnits: 'pixels',
      billboard: false,
      updateTriggers: { getPosition: [hour, departOffsetH], getAngle: [hour, departOffsetH], getSize: selectedRoute },
    })
    const truckLabels = new TextLayer<(typeof trucks)[number]>({
      id: 'truck-labels',
      data: trucks,
      getPosition: (d) => d.pos,
      getText: (d) => routeLetter(d.i),
      getSize: 13,
      getColor: [255, 255, 255],
      getPixelOffset: [16, -16],
      fontWeight: 700,
      outlineWidth: 3,
      outlineColor: [10, 18, 24, 255],
      fontSettings: { sdf: true },
      updateTriggers: { getPosition: [hour, departOffsetH] },
    })
    return [heat, truckIcons, truckLabels]
  }, [plan, hour, zoom, departOffsetH, selectedRoute])

  const hoveredCp = plan && hovered ? plan.routes[hovered.route]?.checkpoints[hovered.index] : null

  return (
    <div className="map-wrap">
      <Map
        ref={mapRef}
        initialViewState={INITIAL_VIEW}
        mapStyle={MAP_STYLE}
        onZoomEnd={(e) => setZoom(e.viewState.zoom)}
        onMoveEnd={(e) => setZoom(e.viewState.zoom)}
        style={{ width: '100%', height: '100%' }}
        attributionControl={{ compact: true }}
      >
        <DeckOverlay layers={[...timeLayers.slice(0, 1), ...staticLayers, ...timeLayers.slice(1)]} />
      </Map>
      {hoveredCp && pointer && plan && (
        <CheckpointTooltip
          checkpoint={hoveredCp}
          routeName={plan.routes[hovered!.route].name}
          x={pointer.x}
          y={pointer.y}
        />
      )}
    </div>
  )
}
