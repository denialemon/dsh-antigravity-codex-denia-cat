import { spawn } from 'node:child_process'
import {
  appendFileSync,
  copyFileSync,
  cpSync,
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  renameSync,
  rmSync,
  statSync,
  unlinkSync,
} from 'node:fs'
import { homedir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { createInterface } from 'node:readline'
import { fileURLToPath } from 'node:url'
import {
  CompanionMessageKind,
  createMessage,
  encodeMessage,
} from './protocol.js'

const here = dirname(fileURLToPath(import.meta.url))
const packageRoot = resolve(here, '..')
const defaultHelperScript = resolve(packageRoot, 'runtime', 'helper.py')
const bundledWinHelper = resolve(packageRoot, 'runtime', 'bin', 'win32-x64', 'dsh-Denia-cat-helper.exe')
const packageVersion = JSON.parse(readFileSync(resolve(packageRoot, 'package.json'), 'utf8')).version

const COLD_START_TIMEOUT_MS = 180000
const WARM_START_TIMEOUT_MS = 60000
const STALE_TEMP_AGE_MS = 24 * 60 * 60 * 1000

function defaultLocalAppData() {
  return process.env.LOCALAPPDATA || join(homedir(), 'AppData', 'Local')
}

function defaultLogPath() {
  if (process.env.DSH_DENIA_LOG_FILE === 'off') return undefined
  if (process.env.DSH_DENIA_LOG_FILE) return process.env.DSH_DENIA_LOG_FILE
  if (process.platform === 'win32') {
    return join(defaultLocalAppData(), 'dsh-Denia-cat', 'logs', 'helper.log')
  }
  return join(homedir(), '.local', 'state', 'dsh-Denia-cat', 'helper.log')
}

function createLogWriter(filePath) {
  if (!filePath) return { path: undefined, write() {} }
  let ready = false
  return {
    path: filePath,
    write(level, msg) {
      try {
        if (!ready) {
          mkdirSync(dirname(filePath), { recursive: true })
          ready = true
        }
        appendFileSync(filePath, `${new Date().toISOString()} [${level}] ${msg}\n`, 'utf8')
      } catch {
        // Ignore logging errors.
      }
    },
  }
}

function cacheWindowsHelper(bundledPath) {
  const sourceSize = statSync(bundledPath).size
  const safeVersion = String(packageVersion || '0.1.0').replaceAll(/[^a-zA-Z0-9._-]/g, '_')
  const cacheDir = resolve(defaultLocalAppData(), 'dsh-Denia-cat', safeVersion)
  const cachedExe = resolve(cacheDir, `dsh-Denia-cat-helper-${sourceSize}.exe`)
  const cachedManifest = resolve(cacheDir, 'assets', 'pet-manifest.json')
  const assetsSource = resolve(packageRoot, 'assets')

  const exeReady = existsSync(cachedExe) && statSync(cachedExe).size === sourceSize
  if (exeReady && existsSync(cachedManifest)) return cachedExe

  mkdirSync(cacheDir, { recursive: true })
  if (!exeReady) {
    const tmp = `${cachedExe}.${process.pid}.tmp`
    try {
      copyFileSync(bundledPath, tmp)
      if (!existsSync(cachedExe)) {
        renameSync(tmp, cachedExe)
      } else if (statSync(cachedExe).size !== sourceSize) {
        unlinkSync(cachedExe)
        renameSync(tmp, cachedExe)
      }
    } finally {
      if (existsSync(tmp)) {
        try { unlinkSync(tmp) } catch {}
      }
    }
  }
  if (!existsSync(cachedManifest)) {
    cpSync(assetsSource, resolve(cacheDir, 'assets'), { recursive: true })
  }
  return cachedExe
}

function cleanStaleTemp(tempDir) {
  try {
    mkdirSync(tempDir, { recursive: true })
    const now = Date.now()
    for (const entry of readdirSync(tempDir, { withFileTypes: true })) {
      if (!entry.isDirectory() || !entry.name.startsWith('_MEI')) continue
      const full = join(tempDir, entry.name)
      try {
        if (now - statSync(full).mtimeMs > STALE_TEMP_AGE_MS) {
          rmSync(full, { recursive: true, force: true })
        }
      } catch {
        // Still owned by another running process.
      }
    }
  } catch {
    // Non-fatal.
  }
}

function sanitizeEnv(baseEnv, overrides = {}, tempDir = undefined) {
  const env = { ...baseEnv, ...overrides }
  for (const key of Object.keys(env)) {
    if (key.toUpperCase() === 'ELECTRON_RUN_AS_NODE') delete env[key]
  }
  if (tempDir) {
    for (const key of Object.keys(env)) {
      const upper = key.toUpperCase()
      if (upper === 'TEMP' || upper === 'TMP' || upper === 'TMPDIR') delete env[key]
    }
    env.TEMP = tempDir
    env.TMP = tempDir
    env.TMPDIR = tempDir
  }
  return env
}

function resolveLaunch(options) {
  if (options.command) {
    return { command: options.command, args: options.args ?? [options.helperPath || defaultHelperScript] }
  }
  if (process.platform === 'win32' && existsSync(bundledWinHelper)) {
    try {
      return { command: cacheWindowsHelper(bundledWinHelper), args: [] }
    } catch {
      return { command: bundledWinHelper, args: [] }
    }
  }
  const py = process.env.DSH_DENIA_PYTHON || (process.platform === 'win32' ? 'python' : 'python3')
  return { command: py, args: [options.helperPath || defaultHelperScript] }
}

export class HelperProcess {
  constructor(options = {}, logger = console) {
    this.options = options
    this.logger = logger
    this.child = undefined
    this.queue = []
    this.snapshot = new Map()
    this.spawned = false
    this.hasEverSpawned = false
    this.stopping = false
    this.restartSuppressed = false
    this.startFailures = 0
    this.restartTimer = undefined
    this.heartbeatTimer = undefined
    this.startupTimer = undefined
    this.lastPongAt = 0
    this.lastStartAt = 0
    this.readyAt = 0
    this.log = createLogWriter(options.logFile !== undefined ? options.logFile : defaultLogPath())
    this.tempDir = options.command
      ? undefined
      : (process.platform === 'win32' ? join(defaultLocalAppData(), 'dsh-Denia-cat', 'tmp') : undefined)
  }

  start() {
    if (this.child || this.stopping || this.restartSuppressed) return this.child
    let child
    const timeoutMs = this.options.startupTimeoutMs ?? (this.hasEverSpawned ? WARM_START_TIMEOUT_MS : COLD_START_TIMEOUT_MS)
    try {
      const launch = resolveLaunch(this.options)
      const extraArgs = []
      if (this.options.headless || process.env.DSH_DENIA_HEADLESS === '1') extraArgs.push('--headless')
      if (this.tempDir) cleanStaleTemp(this.tempDir)
      const env = sanitizeEnv(process.env, this.options.env, this.tempDir)
      this.lastStartAt = Date.now()
      this.log.write('INFO', `spawning: ${launch.command} ${[...launch.args, ...extraArgs].join(' ')}`)
      child = spawn(launch.command, [...launch.args, ...extraArgs], {
        cwd: this.options.cwd || packageRoot,
        env,
        stdio: ['pipe', 'pipe', 'pipe'],
        windowsHide: true,
      })
    } catch (error) {
      this.logger.error?.(`dsh-Denia-cat helper failed to start: ${error.message}`)
      this.log.write('ERROR', `launch failed: ${error.message}`)
      this.#countFailure(error.message)
      return undefined
    }

    this.child = child
    child.stdin.on('error', () => {})
    child.stdout.on('error', () => {})
    child.stderr.on('error', () => {})

    child.once('spawn', () => {
      this.log.write('INFO', `spawned pid=${child.pid}`)
      this.startupTimer = setTimeout(() => {
        if (this.child === child && !this.spawned) {
          this.log.write('ERROR', `startup timed out after ${timeoutMs}ms; killing pid=${child.pid}`)
          child.kill()
        }
      }, timeoutMs)
      this.startupTimer.unref?.()
    })

    child.once('error', (error) => {
      this.log.write('ERROR', `spawn error: ${error.message}`)
      if (this.child !== child) return
      this.#cleanupChild()
      if (!this.stopping && !this.restartSuppressed) this.#countFailure(error.message)
    })

    child.once('exit', (code, signal) => {
      if (this.child !== child) return
      const wasReady = this.spawned
      const runtimeMs = this.readyAt > 0 ? Date.now() - this.readyAt : 0
      this.log.write('INFO', `exited code=${code} signal=${signal} ready=${wasReady} runtimeMs=${runtimeMs}`)
      this.#cleanupChild()
      if (this.stopping || this.restartSuppressed) return
      if (!wasReady || runtimeMs < 20000) {
        this.#countFailure(`exited code=${code} signal=${signal}`)
      } else {
        this.startFailures = 0
        this.#scheduleRestart()
      }
    })

    createInterface({ input: child.stdout }).on('line', (line) => this.#handleReply(line))
    createInterface({ input: child.stderr }).on('line', (line) => {
      if (!line.trim()) return
      this.log.write('WARN', `stderr: ${line.slice(0, 1500)}`)
    })
    return child
  }

  send(message) {
    this.#remember(message)
    const line = encodeMessage(message)
    if (!this.child || !this.spawned || !this.child.stdin.writable || this.child.stdin.destroyed) {
      if (this.queue.length >= 128) this.queue.shift()
      this.queue.push(line)
      return
    }
    this.child.stdin.write(line)
  }

  stop(reason = 'plugin-disposed') {
    this.stopping = true
    this.#clearTimers()
    const child = this.child
    if (!child) return
    const shutdownLine = encodeMessage(createMessage(CompanionMessageKind.SHUTDOWN, { reason }))
    if (this.spawned && child.stdin.writable && !child.stdin.destroyed) {
      try {
        child.stdin.write(shutdownLine)
        child.stdin.end()
      } catch {}
    } else {
      try { child.kill() } catch {}
    }
    const killer = setTimeout(() => {
      if (this.child === child) {
        try { child.kill() } catch {}
      }
    }, this.options.shutdownTimeoutMs ?? 5000)
    killer.unref?.()
  }

  #remember(message) {
    if (['hello', 'state', 'task', 'config', 'balance'].includes(message.kind)) {
      this.snapshot.set(message.kind, encodeMessage(message))
    }
  }

  #handleReply(line) {
    if (!line.trim()) return
    try {
      const reply = JSON.parse(line)
      if (reply?.protocolVersion !== 1) return
      if (reply.kind === CompanionMessageKind.READY) {
        if (this.spawned) return
        const first = !this.hasEverSpawned
        this.hasEverSpawned = true
        this.spawned = true
        this.readyAt = Date.now()
        this.lastPongAt = Date.now()
        this.#clearStartupTimer()
        this.log.write('INFO', `ready after ${this.readyAt - this.lastStartAt}ms`)
        const payload = first
          ? this.queue.splice(0).join('')
          : `${[...this.snapshot.values()].join('')}${this.queue.splice(0).join('')}`
        if (payload && this.child?.stdin.writable) this.child.stdin.write(payload)
        this.#startHeartbeat()
        return
      }
      if (reply.kind === CompanionMessageKind.PONG) {
        this.lastPongAt = Date.now()
        return
      }
      if (reply.kind === CompanionMessageKind.CLOSED) {
        this.restartSuppressed = true
        return
      }
      if (reply.kind === CompanionMessageKind.SETTINGS) {
        this.options.onSettingsChange?.(reply)
        return
      }
      if (reply.kind === CompanionMessageKind.REFRESH_BALANCE) {
        this.options.onRefreshBalance?.()
      }
    } catch {
      // Ignore non-JSON stdout lines.
    }
  }

  #startHeartbeat() {
    const interval = this.options.heartbeatMs ?? 5000
    if (interval <= 0) return
    const timeout = Math.max(interval * 3, 15000)
    this.heartbeatTimer = setInterval(() => {
      if (!this.child || !this.spawned) return
      if (Date.now() - this.lastPongAt > timeout) {
        this.log.write('ERROR', 'heartbeat timed out; killing helper')
        this.child.kill()
        return
      }
      this.send(createMessage(CompanionMessageKind.PING))
    }, interval)
    this.heartbeatTimer.unref?.()
  }

  #cleanupChild() {
    this.child = undefined
    this.spawned = false
    this.readyAt = 0
    this.#clearTimers()
  }

  #clearStartupTimer() {
    if (this.startupTimer) clearTimeout(this.startupTimer)
    this.startupTimer = undefined
  }

  #clearTimers() {
    this.#clearStartupTimer()
    if (this.heartbeatTimer) clearInterval(this.heartbeatTimer)
    this.heartbeatTimer = undefined
    if (this.restartTimer) clearTimeout(this.restartTimer)
    this.restartTimer = undefined
  }

  #countFailure(reason) {
    this.startFailures += 1
    const maxFailures = this.options.maxStartFailures ?? 5
    if (this.startFailures >= maxFailures) {
      this.restartSuppressed = true
      this.logger.error?.(`dsh-Denia-cat helper failed ${this.startFailures} times (${reason}); disabling until restart`)
      return
    }
    this.#scheduleRestart()
  }

  #scheduleRestart() {
    if (this.restartTimer || this.stopping || this.restartSuppressed) return
    this.restartTimer = setTimeout(() => {
      this.restartTimer = undefined
      this.start()
    }, this.options.restartDelayMs ?? 1000)
    this.restartTimer.unref?.()
  }
}
