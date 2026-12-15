import { defineConfig } from 'vite'

const proxy = { '/hirsel': { target: 'ws://127.0.0.1:8080', ws: true } }
export default defineConfig({
  server: { port: 5173, strictPort: true, proxy },
  preview: { port: 4173, strictPort: true, proxy },
  build: { target: 'es2023' },
})
