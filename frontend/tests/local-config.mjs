import assert from 'node:assert/strict'
import { createServer as httpServer, request } from 'node:http'
import { createServer } from 'vite'
import { mkdir, writeFile, rm, readdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const privateRoot = path.join(root, '.campuscheck-local')
const fixture = path.join(privateRoot, 'config-test-' + Date.now())
const previous = Object.fromEntries(['API_PROXY_TARGET', 'CAMPUSCHECK_LOCAL_HTTP', '__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS'].map(name => [name, process.env[name]]))
let vite
const api = httpServer((req, res) => {
  res.writeHead(req.url === '/api/health' ? 200 : 404, { 'Content-Type': 'application/json' })
  res.end(JSON.stringify({ status: 'ok', database: 'ok', route: req.url }))
})
function call(port, route, host = 'localhost') {
  return new Promise((resolve, reject) => {
    const req = request({ hostname: '127.0.0.1', port, path: encodeURI(route), headers: { host } }, res => {
      const chunks = []
      res.on('data', chunk => chunks.push(chunk))
      res.on('end', () => resolve({ status: res.statusCode, body: Buffer.concat(chunks).toString() }))
    })
    req.on('error', reject)
    req.end()
  })
}
try {
  await new Promise(resolve => api.listen(0, '127.0.0.1', resolve))
  process.env.API_PROXY_TARGET = 'http://127.0.0.1:' + api.address().port
  process.env.CAMPUSCHECK_LOCAL_HTTP = '1'
  delete process.env.__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS
  await mkdir(fixture, { recursive: true })
  await writeFile(path.join(fixture, 'private.txt'), 'synthetic private local runtime file')
  vite = await createServer({ root: path.join(root, 'frontend'), configFile: path.join(root, 'frontend/vite.config.js'),
    logLevel: 'silent', server: { host: '127.0.0.1', port: 0, strictPort: true } })
  await vite.listen()
  const address = vite.httpServer.address()
  assert.equal(address.address, '127.0.0.1')
  assert.equal(vite.config.server.https, undefined)
  assert.equal(vite.config.server.allowedHosts.includes('localhost'), true)
  assert.equal((await call(address.port, '/')).status, 200)
  assert.equal((await call(address.port, '/', 'untrusted.example')).status, 403)
  const health = await call(address.port, '/api/health')
  assert.equal(health.status, 200)
  assert.equal(JSON.parse(health.body).route, '/api/health')
  const privateFiles = [path.join(root, '.env'), path.join(fixture, 'private.txt')]
  const backups = await readdir(path.join(root, '.local-backups'), { withFileTypes: true }).catch(() => [])
  const backup = backups.find(entry => entry.isDirectory())
  if (backup) privateFiles.push(path.join(root, '.local-backups', backup.name, 'manifest.json'))
  for (const filename of privateFiles) {
    const result = await call(address.port, '/@fs/' + filename.replaceAll('\\', '/'))
    assert.equal(result.status, 403)
  }
  console.log('PASS: loopback binding, localhost UI, relative /api proxy, foreign host rejection and private file protection')
} finally {
  if (vite) await vite.close()
  api.closeAllConnections()
  await new Promise(resolve => api.close(resolve))
  for (const [name, value] of Object.entries(previous)) {
    if (value === undefined) delete process.env[name]
    else process.env[name] = value
  }
  assert.equal(path.dirname(path.resolve(fixture)).toLowerCase(), path.resolve(privateRoot).toLowerCase())
  await rm(fixture, { recursive: true, force: true })
}
