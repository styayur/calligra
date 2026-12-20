import { uiText } from "../i18n"
import { candidateCompatible, type CandidatePolicy } from './candidatePolicy'
import type { Glyph } from '../types'
import type { GlyphPack, PackedGlyph } from './glyphPacks'

export const PRIVATE_DATASET = '个人字库'

function openLibrary(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open('calligra-private-library', 2)
    request.onupgradeneeded = (event) => {
      const db = request.result
      if (event.oldVersion < 1) {
        db.createObjectStore('glyphs', { keyPath: 'id' }).createIndex('character', 'character')
        db.createObjectStore('scans')
      }
      if (event.oldVersion < 2) {
        db.createObjectStore('packs', { keyPath: 'id' })
        const packed = db.createObjectStore('packedGlyphs', { keyPath: 'id' })
        packed.createIndex('character', 'character')
        packed.createIndex('packId', 'packId')
      }
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

// Keep the connection warm during a series of lookups or chunk commits. Each
// transaction still sees the latest receipts, including changes from other tabs.
let connection: Promise<IDBDatabase> | undefined
let idle: ReturnType<typeof setTimeout> | undefined
async function libraryTransaction(stores: string | string[], mode: IDBTransactionMode) {
  connection ??= openLibrary().catch(error => { connection = undefined; throw error })
  const db = await connection
  const close = () => {
    clearTimeout(idle)
    db.onclose = db.onversionchange = null
    connection = undefined
    db.close()
  }
  db.onclose = db.onversionchange = close
  clearTimeout(idle)
  idle = setTimeout(close, 1500)
  return db.transaction(stores, mode)
}

async function read<T>(store: string, operation: (store: IDBObjectStore) => IDBRequest<T>) {
  const tx = await libraryTransaction(store, 'readonly')
  return new Promise<T>((resolve, reject) => {
    const request = operation(tx.objectStore(store))
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

export function privateGlyphs(character?: string, policy: CandidatePolicy = {}) {
  const items = read<Glyph[]>('glyphs', (store) =>
    character ? store.index('character').getAll(character) : store.getAll(),
  )
  return items.then((glyphs) => glyphs.filter((glyph) => candidateCompatible(glyph, policy)))
}

export function originalScan(checksum: string) {
  return read<Blob | undefined>('scans', (store) => store.get(checksum))
}

export async function savePrivateGlyphs(scan: File, checksum: string, glyphs: Glyph[]) {
  const db = await openLibrary()
  try {
    await new Promise<void>((resolve, reject) => {
      const transaction = db.transaction(['glyphs', 'scans'], 'readwrite')
      transaction.oncomplete = () => resolve()
      transaction.onabort = () => reject(transaction.error ?? new Error(uiText("个人字库写入失败")))
      transaction.objectStore('scans').put(scan, checksum)
      const library = transaction.objectStore('glyphs')
      for (const glyph of glyphs) library.put(glyph)
    })
  } finally {
    db.close()
  }
}

export async function deletePrivateGlyph(id: string) {
  const db = await openLibrary()
  try {
    await new Promise<void>((resolve, reject) => {
      const transaction = db.transaction(['glyphs', 'scans'], 'readwrite')
      transaction.oncomplete = () => resolve()
      transaction.onabort = () => reject(transaction.error)
      const glyphs = transaction.objectStore('glyphs')
      const request = glyphs.get(id)
      request.onsuccess = () => {
        const checksum = (request.result as Glyph | undefined)?.source.source_checksum
        glyphs.delete(id)
        if (!checksum) return
        const cursor = glyphs.openCursor()
        cursor.onsuccess = () => {
          const current = cursor.result
          if (!current) transaction.objectStore('scans').delete(checksum)
          else if ((current.value as Glyph).source.source_checksum !== checksum) current.continue()
        }
      }
    })
  } finally {
    db.close()
  }
}

// This local acceleration hint never enters a portable backup. Old and
// restored schema-2 packs get a full verification on the next update.
type LocalPack = GlyphPack & { committed?: Record<string, number> }

function portablePack({ committed: _, ...pack }: LocalPack): GlyphPack {
  return pack
}

export async function installedPacks() {
  return (await read<LocalPack[]>('packs', (store) => store.getAll())).map(portablePack)
}

export async function committedChunk(pack: GlyphPack, digest: string, count: number) {
  const local = await read<LocalPack | undefined>('packs', store => store.get(pack.id))
  if (local && local.version === pack.version && local.name === pack.name && local.source === pack.source &&
      local.committed?.[digest] === count) return local.count
}

async function packTransaction<T>(mode: IDBTransactionMode, run: (
  packs: IDBObjectStore, glyphs: IDBObjectStore, finish: (result: T) => void, fail: (error: Error) => void,
) => void): Promise<T> {
  const tx = await libraryTransaction(['packs', 'packedGlyphs'], mode)
  return new Promise<T>((resolve, reject) => {
    let result: T
    let failure: Error | undefined
    tx.oncomplete = () => resolve(result)
    tx.onabort = () => reject(failure ?? tx.error ?? new Error(uiText("字库事务失败")))
    run(tx.objectStore('packs'), tx.objectStore('packedGlyphs'), (value) => { result = value }, (error) => {
      failure = error
      tx.abort()
    })
  })
}

// Cursor iteration bounds decoded image memory even when a corpus has 100k rows.
export function packedGlyphs(character?: string, policy: CandidatePolicy = {},
  options: { offset?: number; limit?: number; matches?: (glyph: Glyph) => boolean; signal?: AbortSignal } = {}) {
  return packTransaction<Glyph[]>('readonly', (packs, glyphs, finish) => {
    const request = packs.getAll()
    request.onsuccess = () => {
      const enabled = new Set((request.result as GlyphPack[])
        .filter((pack) => pack.enabled && (!policy.dataset || policy.dataset === pack.name)).map((pack) => pack.id))
      if (!enabled.size) { finish([]); return }
      const items = character ? glyphs.index('character').openCursor(character)
        : enabled.size === 1 ? glyphs.index('packId').openCursor([...enabled][0]) : glyphs.openCursor()
      const result: Glyph[] = []
      let skip = options.offset ?? 0
      items.onsuccess = () => {
        const cursor = items.result
        if (!cursor || options.signal?.aborted) { finish(result); return }
        const glyph = cursor.value as PackedGlyph
        if (enabled.has(glyph.packId) && candidateCompatible(glyph, policy) && (!options.matches || options.matches(glyph))) {
          if (skip) skip--
          else result.push(glyph)
        }
        if (options.limit && result.length >= options.limit) finish(result)
        else cursor.continue()
      }
    }
  })
}

export function installGlyphPack(pack: GlyphPack, records: PackedGlyph[], digest?: string) {
  return packTransaction<number>('readwrite', (packs, glyphs, finish, fail) => {
    const request = packs.get(pack.id)
    request.onsuccess = () => {
      const previous = request.result as LocalPack | undefined
      if (previous && (previous.version !== pack.version || previous.name !== pack.name || previous.source !== pack.source)) {
        fail(new Error(uiText("此字库已安装不同版本或来源，请先卸载")))
        return
      }
      const names = packs.getAll()
      names.onsuccess = () => {
        if (pack.name === PRIVATE_DATASET || (names.result as GlyphPack[]).some((item) => item.id !== pack.id && item.name === pack.name)) {
          fail(new Error(uiText("字库名称已使用")))
          return
        }
        const unique = new Map(records.map(record => [record.id, record]))
        if (!unique.size || [...unique.values()].some(record => record.packId !== pack.id)) {
          fail(new Error(uiText("无效的字库分包清单")))
          return
        }
        // One bounded batch of key-only checks instead of recounting the whole
        // library for every part. IndexedDB serializes concurrent writers.
        let remaining = unique.size
        let count = previous?.count ?? 0
        let overlap = false
        const done = () => {
          if (--remaining) return
          // An actual change of rights or metadata invalidates older proofs.
          const committed = !overlap && previous?.committed ? previous.committed : {}
          if (digest && /^[a-f0-9]{64}$/.test(digest)) committed[digest] = unique.size
          packs.put({ ...portablePack(pack), enabled: previous?.enabled ?? pack.enabled, count, committed })
          finish(count)
        }
        for (const record of unique.values()) {
          const key = glyphs.getKey(record.id)
          key.onsuccess = () => {
            if (key.result === undefined) {
              count++
              glyphs.add(record)
              done()
              return
            }
            const old = glyphs.get(record.id)
            old.onsuccess = () => {
              if (old.result?.packId !== pack.id) {
                fail(new Error(uiText("无效的字库分包清单")))
                return
              }
              if (JSON.stringify(old.result) !== JSON.stringify(record)) {
                overlap = true
                glyphs.put(record)
              }
              done()
            }
          }
        }
      }
    }
  })
}

export function enableGlyphPack(id: string, enabled: boolean) {
  return packTransaction<void>('readwrite', (packs, _, finish, fail) => {
    const request = packs.get(id)
    request.onsuccess = () => {
      if (!request.result) { fail(new Error(uiText("字库已卸载"))); return }
      packs.put({ ...request.result, enabled })
      finish(undefined)
    }
  })
}

export function removeGlyphPack(id: string) {
  return packTransaction<void>('readwrite', (packs, glyphs, finish) => {
    packs.delete(id)
    const request = glyphs.index('packId').openCursor(id)
    request.onsuccess = () => {
      const cursor = request.result
      if (!cursor) { finish(undefined); return }
      cursor.delete()
      cursor.continue()
    }
  })
}


export interface LibraryContents {
  glyphs: Glyph[]
  scans: { checksum: string; file: Blob }[]
  packs: GlyphPack[]
  packedGlyphs: PackedGlyph[]
}
const backupStores = ['glyphs', 'scans', 'packs', 'packedGlyphs']

export async function snapshotLibrary(includePacks = true, maxRows = Infinity): Promise<LibraryContents> {
  const db = await openLibrary()
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(backupStores)
      const glyphs = tx.objectStore('glyphs').getAll()
      const scans = tx.objectStore('scans')
      const files = scans.getAll()
      const keys = scans.getAllKeys()
      const packs = includePacks ? tx.objectStore('packs').getAll() : undefined
      let packed: IDBRequest<PackedGlyph[]> | undefined
      let oversized = false
      for (const name of includePacks ? backupStores : ['glyphs', 'scans']) {
        const count = tx.objectStore(name).count()
        count.onsuccess = () => {
          if (count.result > maxRows) { oversized = true; tx.abort() }
          else if (name === 'packedGlyphs') packed = tx.objectStore(name).getAll()
        }
      }
      tx.onabort = () => reject(oversized ? new Error(uiText("备份记录过多，请单独备份个人字形。")) : tx.error)
      tx.oncomplete = () => resolve({
        glyphs: glyphs.result,
        scans: files.result.map((file, index) => ({ checksum: String(keys.result[index]), file })),
        packs: (packs?.result ?? []).map(portablePack),
        packedGlyphs: packed?.result ?? [],
      })
    })
  } finally {
    db.close()
  }
}

/** Merge a validated snapshot. Any conflicting ID aborts the entire write. */
export async function restoreLibrary(contents: LibraryContents): Promise<void> {
  const db = await openLibrary()
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(backupStores, 'readwrite')
      let conflict = false
      tx.oncomplete = () => resolve()
      tx.onabort = () => reject(conflict
        ? new Error(uiText("备份与现有字库存在冲突，未写入任何记录。"))
        : tx.error ?? new Error(uiText("个人字库恢复失败")))
      const merge = (store: IDBObjectStore, id: string, value: Glyph | GlyphPack | Blob) => {
        const existing = store.get(id)
        existing.onsuccess = () => {
          if (existing.result === undefined) {
            if (store.keyPath) store.add(value)
            else store.add(value, id)
          } else if (!(value instanceof Blob) &&
            JSON.stringify(store.name === 'packs' ? portablePack(existing.result) : existing.result) !== JSON.stringify(value)) {
            conflict = true
            tx.abort()
          }
          // Scan keys have already been validated against the original bytes.
        }
      }
      for (const item of contents.glyphs) merge(tx.objectStore('glyphs'), item.id, item)
      for (const scan of contents.scans) merge(tx.objectStore('scans'), scan.checksum, scan.file)
      const installed = tx.objectStore('packs').getAll()
      installed.onsuccess = () => {
        const names = new Map<string, string>(installed.result.map((pack) => [pack.name, pack.id]))
        for (const pack of contents.packs) {
          if (names.has(pack.name) && names.get(pack.name) !== pack.id) {
            conflict = true
            tx.abort()
            return
          }
          merge(tx.objectStore('packs'), pack.id, portablePack(pack))
        }
      }
      for (const item of contents.packedGlyphs) merge(tx.objectStore('packedGlyphs'), item.id, item)
    })
  } finally {
    db.close()
  }
}
