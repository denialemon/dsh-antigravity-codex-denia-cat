let plugin
try {
  plugin = await import('./plugin.js')
} catch (error) {
  const detail = error instanceof Error ? error.message : String(error)
  console.error(
    '[dsh-Denia-cat] 插件加载失败，已自动停用（不影响 DSH 其他功能）。\n'
    + `[dsh-Denia-cat] 原因: ${detail}`,
  )
  plugin = { name: 'dsh-Denia-cat', inject: [], apply() {} }
}

export const name = plugin.name
export const inject = plugin.inject
export const Config = plugin.Config
export const CompanionMessageKind = plugin.CompanionMessageKind
export const CompanionReducer = plugin.CompanionReducer
export const CompanionState = plugin.CompanionState
export const HelperProcess = plugin.HelperProcess

export function apply(ctx, config = {}) {
  return plugin.apply(ctx, config)
}
