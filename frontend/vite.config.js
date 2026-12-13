import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

const envDir = fileURLToPath(new URL('..', import.meta.url))

export default defineConfig(({ mode }) => {
  const { API_PROXY_TARGET, DEV_HTTPS_CERT, DEV_HTTPS_KEY } = loadEnv(mode, envDir, ['API_', 'DEV_HTTPS_'])
  const localHttp = process.env.CAMPUSCHECK_LOCAL_HTTP === '1'
  const apiTarget = API_PROXY_TARGET || 'http://127.0.0.1:8000'
  const proxy = {
    '/api': { target: apiTarget, ws: true },
    '/ws': { target: apiTarget, ws: true },
  }
  if (!localHttp && Boolean(DEV_HTTPS_CERT) !== Boolean(DEV_HTTPS_KEY)) {
    throw new Error('Set both DEV_HTTPS_CERT and DEV_HTTPS_KEY to enable local HTTPS.')
  }
  const https = !localHttp && DEV_HTTPS_CERT
    ? { cert: readFileSync(DEV_HTTPS_CERT), key: readFileSync(DEV_HTTPS_KEY) }
    : undefined
  return {
    plugins: [react(), tailwindcss()],
    envDir,
    server: {
      host: '127.0.0.1',
      proxy,
      https,
      allowedHosts: ['localhost'],
      fs: {
        deny: ['.env', '.env.*', '*.{crt,pem,key,token,dpapi}', '**/.git/**', '**/.local-backups/**', '**/.campuscheck-local/**', '**/backend/data/**', '**/*.face-images/**', '**/*.sqlite3*'],
      },
    },
    preview: { host: '127.0.0.1', proxy, https },
  }
})
