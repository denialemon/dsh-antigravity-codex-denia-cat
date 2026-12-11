import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { dirname, join } from 'node:path'
import Schema from '@deepseek-ai/schemastery'

export function plainConfig(config) {
  if (config && typeof config.get === 'function') return plainConfig(config.get())
  if (Array.isArray(config)) return config.map(plainConfig)
  if (config && typeof config === 'object') {
    return Object.fromEntries(Object.entries(config).map(([k, v]) => [k, plainConfig(v)]))
  }
  return config
}

export function defaultUserSettingsPath() {
  return join(homedir(), '.dsh', 'dsh-Denia-cat', 'user-settings.json')
}

export function createUserSettingsStore(filePath = defaultUserSettingsPath()) {
  let overrides = {}
  try {
    if (existsSync(filePath)) {
      const parsed = JSON.parse(readFileSync(filePath, 'utf8'))
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) overrides = parsed
    }
  } catch {
    overrides = {}
  }
  const persist = () => {
    try {
      mkdirSync(dirname(filePath), { recursive: true })
      writeFileSync(filePath, JSON.stringify(overrides, null, 2), 'utf8')
    } catch {
      // Non-fatal fallback persistence error.
    }
  }
  return {
    apply(hostValues) {
      return { ...hostValues, ...overrides }
    },
    record(patch) {
      overrides = { ...overrides, ...patch }
      persist()
    },
    clear(keys) {
      let changed = false
      for (const k of keys) {
        if (k in overrides) {
          delete overrides[k]
          changed = true
        }
      }
      if (changed) persist()
    },
  }
}

export function createSettingsScope(ctx, schema, config, normalize) {
  const base = normalize(plainConfig(config))
  if (typeof ctx.settings?.register === 'function') {
    const legacySchema = Schema.object(
      Object.fromEntries(Object.entries(schema.dict).map(([k, field]) => [k, field.extra('volatile', false)])),
    )
    return ctx.settings.register('dsh-Denia-cat', legacySchema, { base, applies: 'live' })
  }

  const service = ctx.settings
  const namespace = ctx.fiber?.entry?.options?.id ?? 'dsh-Denia-cat'
  const watchers = new Set()
  let value = base
  let reading = false

  const read = () => {
    if (reading) return value
    reading = true
    try {
      const entry = service?.describe?.().find((row) => row.ns === namespace)
      return normalize({ ...plainConfig(config), ...entry?.value, ...entry?.user })
    } finally {
      reading = false
    }
  }

  const adopt = (next) => {
    if (JSON.stringify(next) === JSON.stringify(value)) return
    value = next
    for (const cb of watchers) cb(value)
  }

  const refresh = () => {
    try {
      adopt(read())
    } catch (error) {
      ctx.logger?.warn?.('dsh-Denia-cat settings refresh failed', error)
    }
  }

  const offDocument = ctx.on?.('settings/document-updated', (ns) => {
    if (ns === namespace && !reading) refresh()
  }, { global: true })
  const offVolatile = ctx.on?.('loader/volatile-update', refresh)

  return {
    namespace,
    get: () => value,
    watch(callback) {
      watchers.add(callback)
      return () => watchers.delete(callback)
    },
    ...(typeof service?.update === 'function' ? {
      async update(patch) {
        await service.update(namespace, patch)
        adopt(normalize({ ...value, ...patch }))
      },
    } : {}),
    dispose() {
      offDocument?.()
      offVolatile?.()
      watchers.clear()
    },
  }
}
