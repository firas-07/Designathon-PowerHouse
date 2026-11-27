import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Production: `npm run build` -> dist/, served by the FastAPI backend on ONE port (http://localhost:8000).
// Development: `npm run dev` (5173) proxies /api to the backend.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  envDir: '..',
  server: { port: 5173, proxy: { '/api': 'http://localhost:8000' } },
})
