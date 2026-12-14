import { defineConfig, loadEnv } from 'vite'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig(({mode}) => {
  const ports = loadEnv(mode, '..', ['FRONTEND_PORT', 'BACKEND_PORT'])
  return {
    plugins: [tailwindcss()],
    server: {
      host: '127.0.0.1', port: Number(ports.FRONTEND_PORT || 5173), strictPort: true,
      fs: { allow: ['.', '../assets/scenes'] },
      proxy: {
        '/health': 'http://127.0.0.1:' + (ports.BACKEND_PORT || 8000),
        '/api': {target: 'http://127.0.0.1:' + (ports.BACKEND_PORT || 8000), ws: true},
      }
    }
  }
})
