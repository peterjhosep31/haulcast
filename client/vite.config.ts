import react from '@vitejs/plugin-react'
import { readFileSync } from 'node:fs'
import { defineConfig } from 'vitest/config'

// The security headers of the deployed site (vercel.json), so `vite preview` serves the
// build under the same Content-Security-Policy and a violation shows up before deploying.
const deployedHeaders: Record<string, string> = Object.fromEntries(
  (JSON.parse(readFileSync(new URL('./vercel.json', import.meta.url), 'utf8')).headers[0].headers as { key: string; value: string }[]).map(
    ({ key, value }) => [key, value],
  ),
)

// In development, /api is forwarded to the Django server so the client
// never hard-codes its address. In production, set VITE_API_URL instead.
export default defineConfig({
  plugins: [react()],
  // MapLibre starts its web worker from its own file URL, which pre-bundling breaks in dev.
  optimizeDeps: { exclude: ['maplibre-gl'] },
  // The map library alone is over 500 KB; it is loaded after the form, not with it.
  build: { chunkSizeWarningLimit: 1300 },
  // The tests run in English, whatever language the machine that runs them uses.
  test: { setupFiles: ['./src/test/english.ts'] },
  preview: { headers: deployedHeaders },
  server: {
    port: 5180,
    strictPort: true,
    proxy: {
      '/api': 'http://127.0.0.1:8020',
    },
  },
})
