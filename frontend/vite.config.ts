import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv } from 'vite';

// Dev server: /api/* is proxied to the backend and the API key is added here,
// so the key never ends up in browser code. (In Docker, nginx does the same job.)
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: {
        '/api': {
          target: env.BACKEND_URL || 'http://localhost:8000',
          changeOrigin: true,
          rewrite: (p) => p.replace(/^\/api/, ''),
          headers: { 'X-API-Key': env.API_KEY || '' },
        },
      },
    },
  };
});
