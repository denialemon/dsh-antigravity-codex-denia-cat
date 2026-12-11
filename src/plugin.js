import { createRequire } from 'node:module'
import Schema from '@deepseek-ai/schemastery'
import { CompanionReducer } from './reducer.js'
import { HelperProcess } from './helper-process.js'
import {
  balanceProviderNamespace,
  createBalanceMonitor,
  createBalanceQuery,
} from './balance.js'
import {
  CompanionMessageKind,
  CompanionState,
  createMessage,
} from './protocol.js'
import {
  createSettingsScope,
  createUserSettingsStore,
} from './settings-scope.js'
import { statusCopy } from './status-copy.js'

const require = createRequire(import.meta.url)
const pkg = require('../package.json')

export const name = 'dsh-Denia-cat'
export const inject = ['sessions', 'settings']

const SOUND_STATES = new Set(['SUCCESS', 'ERROR', 'APPROVAL'])
const BUBBLE_STYLES = new Set(['dark-pink', 'cream-light', 'sakura', 'glass'])

export const Config = Schema.object({
  enabled: Schema.boolean().default(true).description('启用娅娅独立桌面桌宠'),
  scale: Schema.number().min(0.35).max(1.4).step(0.05).default(0.7).role('slider').description('角色大小'),
  bubbleScale: Schema.number().min(0.8).max(1.3).step(0.05).default(1.0).role('slider').description('状态气泡大小'),
  bubbleStyle: Schema.union([
    Schema.const('dark-pink').description('暗夜粉边（默认）'),
    Schema.const('cream-light').description('奶油白'),
    Schema.const('sakura').description('樱花粉雾'),
    Schema.const('glass').description('极简微透'),
  ]).default('dark-pink').description('状态气泡样式'),
  bubbleMode: Schema.union([
    Schema.const('always').description('常驻显示'),
    Schema.const('active').description('仅忙碌/提示时显示'),
    Schema.const('hidden').description('隐藏状态气泡'),
  ]).default('always').description('状态气泡显示模式'),
  rareChance: Schema.number().min(0).max(1).step(0.05).default(0.2).role('slider').description('「舔手」替换其他状态的概率（默认 0.2 = 20%）'),
  soundEnabled: Schema.boolean().default(true).description('启用提示音（对话完成、出错与等待审批）'),
  soundStates: Schema.array(Schema.union([
    Schema.const('SUCCESS').description('对话完成'),
    Schema.const('ERROR').description('工具或回合出错'),
    Schema.const('APPROVAL').description('等待审批'),
  ])).role('checkbox').default(['SUCCESS', 'ERROR', 'APPROVAL']).description('播放提示音的任务场景'),
  balanceEnabled: Schema.boolean().default(true).description('在状态气泡底部显示 DeepSeek 余额'),
  balanceSource: Schema.union([
    Schema.const('auto').description('自动（优先 API Key，其次已登录账户）'),
    Schema.const('api-key').description('DeepSeek API Key'),
    Schema.const('account').description('已登录 DeepSeek 账户'),
  ]).default('auto').description('DeepSeek 余额查询来源'),
  reducedMotion: Schema.boolean().default(false).description('减少动态（固定姿势，保留状态气泡与余额更新）'),
  includeSubagents: Schema.boolean().default(false).description('允许子 Agent 事件驱动桌宠状态'),
  clientTarget: Schema.union([
    Schema.const('auto').description('自动识别'),
    Schema.const('desktop').description('DeepSeek Harness 桌面端'),
    Schema.const('web').description('浏览器 WebUI'),
  ]).default('auto').description('右键菜单“打开 DSH”的目标客户端'),
}).description('娅娅原生桌面置顶桌宠插件（含状态文案、点击摸头、提示音与 DeepSeek 余额）')

for (const [key, field] of Object.entries(Config.dict)) {
  Config.dict[key] = field.volatile()
}

const defaults = Object.freeze({
  enabled: true,
  scale: 0.7,
  bubbleScale: 1.0,
  bubbleStyle: 'dark-pink',
  bubbleMode: 'always',
  rareChance: 0.2,
  soundEnabled: true,
  soundStates: ['SUCCESS', 'ERROR', 'APPROVAL'],
  balanceEnabled: true,
  balanceSource: 'auto',
  reducedMotion: false,
  includeSubagents: false,
  clientTarget: 'auto',
})

function clamp(val, lo, hi, fallback) {
  const num = Number(val)
  if (!Number.isFinite(num)) return fallback
  return Math.min(hi, Math.max(lo, num))
}

function normalizeSoundStates(val) {
  if (!Array.isArray(val)) return [...defaults.soundStates]
  return [...new Set(val.filter((s) => SOUND_STATES.has(s)))]
}

function publicConfig(raw = {}) {
  return {
    enabled: raw.enabled !== false,
    scale: clamp(raw.scale, 0.35, 1.4, defaults.scale),
    bubbleScale: clamp(raw.bubbleScale, 0.8, 1.3, defaults.bubbleScale),
    bubbleStyle: BUBBLE_STYLES.has(raw.bubbleStyle) ? raw.bubbleStyle : defaults.bubbleStyle,
    bubbleMode: ['always', 'active', 'hidden'].includes(raw.bubbleMode) ? raw.bubbleMode : defaults.bubbleMode,
    rareChance: clamp(raw.rareChance, 0, 1, defaults.rareChance),
    soundEnabled: raw.soundEnabled !== false,
    soundStates: normalizeSoundStates(raw.soundStates),
    balanceEnabled: raw.balanceEnabled !== false,
    balanceSource: ['auto', 'api-key', 'account'].includes(raw.balanceSource) ? raw.balanceSource : defaults.balanceSource,
    reducedMotion: raw.reducedMotion === true,
    includeSubagents: raw.includeSubagents === true,
    clientTarget: ['auto', 'desktop', 'web'].includes(raw.clientTarget) ? raw.clientTarget : defaults.clientTarget,
  }
}

function resolveOpenTarget(target) {
  const custom = process.env.DSH_DENIA_WEBUI_URL
  if (custom) return { url: custom, label: '打开 DeepSeek Harness' }
  if (target === 'web') return { url: 'http://127.0.0.1:3080/', label: '打开 DSH WebUI' }
  if (target === 'desktop') return { url: 'dsh://open', label: '打开 DSH 桌面端' }
  const isDesktopHost = Boolean(process.versions?.electron) || String(process.env.DSH_PROFILE || '').includes('desktop')
  return isDesktopHost
    ? { url: 'dsh://open', label: '打开 DSH 桌面端' }
    : { url: 'http://127.0.0.1:3080/', label: '打开 DSH WebUI' }
}

function mountCompanion(ctx, config = {}, logger) {
  const hostSettings = createSettingsScope(ctx, Config, config, publicConfig)
  const overrides = createUserSettingsStore()
  const helperConfig = config.helper ?? {}

  const effective = () => publicConfig(overrides.apply(hostSettings.get()))

  let bridge
  let reducer
  let restartTimer

  const balance = createBalanceMonitor({
    query: createBalanceQuery(ctx, { version: pkg.version }),
    onChange(snapshot) {
      if (bridge) bridge.send(createMessage(CompanionMessageKind.BALANCE, snapshot))
    },
  })

  const helperEnv = (resolved) => {
    const open = resolveOpenTarget(resolved.clientTarget)
    return {
      ...helperConfig.env,
      DSH_DENIA_SCALE: String(resolved.scale),
      DSH_DENIA_BUBBLE_SCALE: String(resolved.bubbleScale),
      DSH_DENIA_BUBBLE_STYLE: String(resolved.bubbleStyle),
      DSH_DENIA_BUBBLE_MODE: String(resolved.bubbleMode),
      DSH_DENIA_RARE_CHANCE: String(resolved.rareChance),
      DSH_DENIA_SOUND_ENABLED: resolved.soundEnabled ? '1' : '0',
      DSH_DENIA_SOUND_STATES: resolved.soundStates.join(','),
      DSH_DENIA_BALANCE_ENABLED: resolved.balanceEnabled ? '1' : '0',
      DSH_DENIA_REDUCED_MOTION: resolved.reducedMotion ? '1' : '0',
      DSH_DENIA_OPEN_URL: open.url,
      DSH_DENIA_OPEN_LABEL: open.label,
    }
  }

  const sendLiveConfig = (resolved) => {
    if (!bridge || !reducer) return
    bridge.options.env = { ...bridge.options.env, ...helperEnv(resolved) }
    for (const msg of reducer.setIncludeSubagents(resolved.includeSubagents)) bridge.send(msg)
    const open = resolveOpenTarget(resolved.clientTarget)
    bridge.send(createMessage(CompanionMessageKind.CONFIG, {
      scale: resolved.scale,
      bubbleScale: resolved.bubbleScale,
      bubbleStyle: resolved.bubbleStyle,
      bubbleMode: resolved.bubbleMode,
      rareChance: resolved.rareChance,
      soundEnabled: resolved.soundEnabled,
      soundStates: resolved.soundStates,
      balanceEnabled: resolved.balanceEnabled,
      reducedMotion: resolved.reducedMotion,
      openUrl: open.url,
      openLabel: open.label,
    }))
  }

  const stopRuntime = (reason = 'settings-change') => {
    bridge?.stop(reason)
    bridge = undefined
    reducer = undefined
  }

  const startRuntime = (resolved) => {
    if (!resolved.enabled) {
      logger.info?.('dsh-Denia-cat is disabled')
      return
    }
    bridge = new HelperProcess({
      ...helperConfig,
      env: helperEnv(resolved),
      onRefreshBalance: () => {
        void balance.refresh(true)
      },
      onSettingsChange: (report) => {
        const patch = {}
        if (Number.isFinite(report.scale)) patch.scale = clamp(report.scale, 0.35, 1.4, defaults.scale)
        if (Number.isFinite(report.bubbleScale)) patch.bubbleScale = clamp(report.bubbleScale, 0.8, 1.3, defaults.bubbleScale)
        if (BUBBLE_STYLES.has(report.bubbleStyle)) patch.bubbleStyle = report.bubbleStyle
        if (['always', 'active', 'hidden'].includes(report.bubbleMode)) patch.bubbleMode = report.bubbleMode
        if (Number.isFinite(report.rareChance)) patch.rareChance = clamp(report.rareChance, 0, 1, defaults.rareChance)
        if (typeof report.soundEnabled === 'boolean') patch.soundEnabled = report.soundEnabled
        if (typeof report.balanceEnabled === 'boolean') patch.balanceEnabled = report.balanceEnabled
        if (typeof report.reducedMotion === 'boolean') patch.reducedMotion = report.reducedMotion
        if (Object.keys(patch).length === 0) return
        overrides.record(patch)
        if ('balanceEnabled' in patch) {
          const next = effective()
          balance.configure(next.enabled && next.balanceEnabled, next.balanceSource)
        }
        if (typeof hostSettings.update === 'function') {
          Promise.resolve(hostSettings.update(patch))
            .then(() => overrides.clear(Object.keys(patch)))
            .catch(() => {})
            .finally(() => {
              if (bridge) sendLiveConfig(effective())
            })
        } else {
          sendLiveConfig(effective())
        }
      },
    }, logger)

    reducer = new CompanionReducer({ includeSubagents: resolved.includeSubagents })
    bridge.start()
    bridge.send(createMessage(CompanionMessageKind.HELLO, {
      state: CompanionState.IDLE,
      host: 'deepseek-harness',
      pluginVersion: pkg.version,
      message: '娅娅 connected to DSH',
    }))
    sendLiveConfig(resolved)
    bridge.send(createMessage(CompanionMessageKind.STATE, {
      state: CompanionState.IDLE,
      phase: 'plugin-start',
      stage: '待机中',
      message: statusCopy('idle', 0),
      detail: 'DSH · 等待任务',
    }))
    const bal = balance.get()
    if (bal.status !== 'disabled') {
      bridge.send(createMessage(CompanionMessageKind.BALANCE, bal))
    }
    logger.info?.('dsh-Denia-cat companion started')
  }

  const initial = effective()
  startRuntime(initial)
  balance.configure(initial.enabled && initial.balanceEnabled, initial.balanceSource)

  const offEvent = ctx.on('session/event', (session, event) => {
    if (!bridge || !reducer) return
    try {
      for (const msg of reducer.handle(session, event)) bridge.send(msg)
    } catch (error) {
      logger.error?.('dsh-Denia-cat failed to handle session/event', error)
    }
  }, { global: true })

  const offDisposed = ctx.on('session/disposed', (session) => {
    if (!bridge || !reducer) return
    try {
      for (const msg of reducer.disposeSession(session)) bridge.send(msg)
    } catch (error) {
      logger.error?.('dsh-Denia-cat failed to handle session/disposed', error)
    }
  }, { global: true })

  const refreshBalance = () => {
    const next = effective()
    balance.configure(next.enabled && next.balanceEnabled, next.balanceSource, true)
  }
  const offCred1 = ctx.on?.('credentials/reference-updated', refreshBalance, { global: true })
  const offCred2 = ctx.on?.('credentials/record-updated', refreshBalance, { global: true })
  const offAcct = ctx.on?.('deepseek-account/signed-out', refreshBalance, { global: true })
  const offProv = ctx.on?.('settings/document-updated', (ns) => {
    if (['llm-deepseek', 'llm-deepseek-api-key', balanceProviderNamespace(ctx)].includes(ns)) refreshBalance()
  }, { global: true })

  const unwatch = hostSettings.watch(() => {
    try {
      const next = effective()
      balance.configure(next.enabled && next.balanceEnabled, next.balanceSource)
      if (!next.enabled) {
        if (restartTimer) clearTimeout(restartTimer)
        restartTimer = undefined
        stopRuntime('settings-disabled')
        return
      }
      if (!bridge) {
        if (restartTimer) clearTimeout(restartTimer)
        restartTimer = setTimeout(() => {
          restartTimer = undefined
          startRuntime(effective())
        }, 300)
        restartTimer.unref?.()
        return
      }
      sendLiveConfig(next)
    } catch (error) {
      logger.error?.('dsh-Denia-cat failed to apply settings', error)
    }
  })

  ctx.effect(() => () => {
    if (restartTimer) clearTimeout(restartTimer)
    offEvent?.()
    offDisposed?.()
    offCred1?.()
    offCred2?.()
    offAcct?.()
    offProv?.()
    unwatch?.()
    hostSettings.dispose?.()
    balance.stop()
    stopRuntime('dsh-host-stop')
  })
}

export function apply(ctx, config = {}) {
  const logger = ctx.logger ?? console
  try {
    mountCompanion(ctx, config, logger)
  } catch (error) {
    logger.error?.(`dsh-Denia-cat activation failed: ${error instanceof Error ? error.message : String(error)}`)
  }
}

export {
  CompanionMessageKind,
  CompanionReducer,
  CompanionState,
  HelperProcess,
}
