import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    proxy: {
      '/venues': 'http://127.0.0.1:8000',
      '/queue': 'http://127.0.0.1:8000',
      '/staff': 'http://127.0.0.1:8000',
      '/auth': 'http://127.0.0.1:8000',
      '/join': 'http://127.0.0.1:8000',
      '/clinical': 'http://127.0.0.1:8000',
      '/clinician': 'http://127.0.0.1:8000',
      '/status': 'http://127.0.0.1:8000',
      '/messages': 'http://127.0.0.1:8000',
      '/confirm': 'http://127.0.0.1:8000',
      '/cancel': 'http://127.0.0.1:8000',
      '/call-next': 'http://127.0.0.1:8000',
      '/finish': 'http://127.0.0.1:8000',
      '/operations': 'http://127.0.0.1:8000',
    },
  },
})
