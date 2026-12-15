import { setWorkerUrl } from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'

// MapLibre 6 finds its worker next to its own module file. Bundlers move
// that file, so point MapLibre at the worker asset explicitly.
setWorkerUrl(workerUrl)
