import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Geliştirmede /api istekleri FastAPI'ye (8000) yönlendirilir; CORS gerekmez
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true, rewrite: (p) => p.replace(/^\/api/, '') },
    },
  },
})
