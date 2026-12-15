import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In development, /api goes to the local Django server. In production the
// app calls VITE_API_BASE (the Render URL) directly.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:8010' },
  },
})
