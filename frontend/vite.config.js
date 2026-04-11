import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 開発環境での API プロキシ先
// - ローカル開発時 : http://localhost:8000  (デフォルト)
// - Docker 開発時  : docker-compose.dev.yml の環境変数 API_TARGET で上書き
//                    (コンテナ内では "http://backend:8000" になる)
const apiTarget = process.env.API_TARGET ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [vue()],
  server: {
    host: '0.0.0.0',   // Docker コンテナ外からのアクセスを許可
    port: 5173,
    proxy: {
      '/api': {
        target: apiTarget,
        changeOrigin: true,
      },
    },
  },
})
