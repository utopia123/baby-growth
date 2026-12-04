import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// 构建产物直接落入后端 app/static/（相对 web/ 的 ../app/static），
// 由 FastAPI 一并托管，部署只有一个容器。
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: '../app/static',
    emptyOutDir: true,
  },
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8080',
      '/healthz': 'http://127.0.0.1:8080',
      '/media': 'http://127.0.0.1:8080',
      '/encyclopedia': 'http://127.0.0.1:8080',
    },
  },
});
