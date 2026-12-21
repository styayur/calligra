const scope = self.registration.scope
const prefix = 'calligra:' + scope + '|'
const generation = prefix + '@@REVISION@@'
const shell = @@SHELL@@
const fonts = @@FONTS@@
const absolute = (file) => new URL(file, scope).href
const resources = @@RESOURCES@@
const shellUrls = new Set([...Object.keys(shell), ...resources.map(([name]) => name)].map(absolute))

async function installShell(cache) {
  const files = Object.keys(shell)
  // Never accept HTML fallback pages or mix files from two Pages deployments.
  const request = (file, integrity) => new Request(absolute(file), { cache: 'no-cache', redirect: 'error', integrity })
  const response = await fetch(request('offline-resources.bin', '@@INTEGRITY@@'))
  if (!response.ok) throw new Error('Offline resources unavailable')
  const bytes = await response.arrayBuffer()
  await cache.addAll(files.map(file => request(file, shell[file])))
  let offset = 0
  for (let index = 0; index < resources.length; index += 16) {
    await Promise.all(resources.slice(index, index + 16).map(([file, length, type]) => {
      const data = new Uint8Array(bytes, offset, length)
      offset += length
      return cache.put(absolute(file), new Response(data, { headers: { 'Content-Type': type } }))
    }))
  }
  // An upgrade must keep already prepared fonts usable without the network.
  for (const key of await caches.keys()) {
    if (!key.startsWith(prefix) || key === generation) continue
    const previous = await caches.open(key)
    for (const file of Object.keys(fonts)) {
      const url = absolute(file)
      const old = await previous.match(url)
      if (old && await matchesFont(old, file)) await cache.put(url, old)
    }
  }
}

self.addEventListener('install', (event) => {
  // The active worker keeps serving its own complete shell until all its tabs close.
  event.waitUntil(caches.open(generation).then(installShell)
    .catch(async (error) => { await caches.delete(generation); throw error }))
})

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const names = await caches.keys()
    await Promise.all(names.filter((name) => name.startsWith(prefix) && name !== generation)
      .map((name) => caches.delete(name)))
    await self.clients.claim()
  })())
})

async function matchesFont(response, file) {
  const digest = await crypto.subtle.digest('SHA-256', await response.clone().arrayBuffer())
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, '0')).join('') === fonts[file]
}

async function cachedFont(cache, file, url, required = false) {
  const cached = await cache.match(url)
  if (cached) return cached
  const response = await fetch(new Request(url, { cache: 'reload', redirect: 'error' }))
  if (!response.ok) throw new Error('Font download failed')
  if (!await matchesFont(response, file)) throw new Error('Font checksum differs from the offline build')
  try {
    await cache.put(url, response.clone())
  } catch (error) {
    // A full browser cache must not block ordinary, online composition.
    if (required || error.name !== 'QuotaExceededError') throw error
  }
  return response
}

self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET' || !request.url.startsWith(scope)) return
  const url = new URL(request.url)
  const file = url.href.slice(scope.length)
  const key = request.mode === 'navigate' && (url.pathname === new URL(scope).pathname ||
    url.pathname === new URL('index.html', scope).pathname) ? absolute('index.html') : url.href
  if (shellUrls.has(key)) {
    event.respondWith(caches.open(generation).then(async (cache) => await cache.match(key) || fetch(request)))
  } else if (Object.hasOwn(fonts, file)) {
    event.respondWith(caches.open(generation).then((cache) => cachedFont(cache, file, url.href)))
  }
})

self.addEventListener('message', (event) => {
  if (!['offline-status', 'offline-prepare'].includes(event.data?.type) || event.ports.length !== 1) return
  const port = event.ports[0]
  event.waitUntil((async () => {
    try {
      const cache = await caches.open(generation)
      const entries = Object.keys(fonts)
      if (event.data.type === 'offline-prepare') {
        for (let i = 0; i < entries.length; i += 2) {
          await Promise.all(entries.slice(i, i + 2).map(file => cachedFont(cache, file, absolute(file), true)))
        }
      }
      const cached = await Promise.all(entries.map((file) => cache.match(absolute(file))))
      port.postMessage({ ready: cached.every(Boolean) })
    } catch {
      port.postMessage({ ready: false })
    }
  })())
})
