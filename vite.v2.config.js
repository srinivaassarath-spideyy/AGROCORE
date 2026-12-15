import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'
const proxy = { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } }
export default defineConfig({
  root: fileURLToPath(new URL('./dashboard-v2', import.meta.url)),
  plugins: [react()],
  server: { host: '127.0.0.1', port: 5174, strictPort: true, proxy },
  preview: { host: '127.0.0.1', port: 4174, strictPort: true, proxy },
})
