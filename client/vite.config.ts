import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In development, /api is forwarded to the Django server so the client
// never hard-codes its address. In production, set VITE_API_URL instead.
export default defineConfig({
  plugins: [react()],
  // MapLibre starts its web worker from its own file URL, which pre-bundling breaks in dev.
  optimizeDeps: { exclude: ['maplibre-gl'] },
  // The map library alone is over 500 KB; it is loaded after the form, not with it.
  build: { chunkSizeWarningLimit: 1300 },
  server: {
    port: 5180,
    strictPort: true,
    proxy: {
      '/api': 'http://127.0.0.1:8020',
    },
  },
})
