import { createHash } from 'node:crypto'
import { readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import type { Plugin, ResolvedConfig } from 'vite'

export function offline(): Plugin {
  let config: ResolvedConfig
  return {
    name: 'calligra-offline',
    apply: 'build',
    configResolved(resolved) { config = resolved },
    closeBundle() {
      const directory = resolve(config.root, config.build.outDir)
      const files = readdirSync(directory, { recursive: true, withFileTypes: true })
        .filter((entry) => entry.isFile())
        .map((entry) => join(entry.parentPath, entry.name).slice(directory.length + 1).replaceAll('\\', '/'))
        .filter((name) => !['service-worker.js', 'offline-resources.bin', '.nojekyll'].includes(name))
        .sort()
      const template = readFileSync(resolve(config.root, 'build/service-worker.js'), 'utf8')
      const digest = createHash('sha256').update(template)
      const fonts: Record<string, string> = {}
      const shell: Record<string, string> = {}
      const resources: [string, number, string][] = []
      const parts: Buffer[] = []
      for (const name of files) {
        const bytes = readFileSync(resolve(directory, name))
        const checksum = createHash('sha256').update(bytes).digest('hex')
        digest.update(JSON.stringify([name, checksum]))
        if (/^fonts\/.*\.(?:gzip|woff2)$/.test(name)) fonts[name] = checksum
        // Send the many small crops and licence files in a single verified request.
        // Keep the original paths for standalone hosting and offline attribution.
        else if (/^(demo|japanese|licenses|fonts)\//.test(name) && !name.endsWith('.html')) {
          const mime = name.endsWith('.png') ? 'image/png' : name.endsWith('.svg') ? 'image/svg+xml'
            : name.endsWith('.json') ? 'application/json' : 'text/plain; charset=utf-8'
          resources.push([name, bytes.length, mime])
          parts.push(bytes)
        } else shell[name] = 'sha256-' + Buffer.from(checksum, 'hex').toString('base64')
      }
      const bundle = Buffer.concat(parts)
      writeFileSync(resolve(directory, 'offline-resources.bin'), bundle)
      const source = template
        .replace('@@REVISION@@', digest.digest('hex'))
        .replace('@@RESOURCES@@', JSON.stringify(resources))
        .replace('@@INTEGRITY@@', 'sha256-' + createHash('sha256').update(bundle).digest('base64'))
        .replace('@@SHELL@@', JSON.stringify(shell))
        .replace('@@FONTS@@', JSON.stringify(fonts))
      writeFileSync(resolve(directory, 'service-worker.js'), source, 'utf8')
    },
  }
}
