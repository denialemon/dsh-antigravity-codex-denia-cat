import test from 'node:test'
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import {
  name,
  inject,
  Config,
  CompanionMessageKind,
  CompanionReducer,
  CompanionState,
} from '../src/index.js'
import { createMessage, encodeMessage } from '../src/protocol.js'
import { balanceSummary, parseAccountBalance, parseApiBalance } from '../src/balance.js'

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, '..')

test('plugin exports expected DSH Cordis contract and v0.2.0 settings', () => {
  assert.equal(name, 'dsh-Denia-cat')
  assert.deepEqual(inject, ['sessions', 'settings'])
  assert.ok(Config)
  assert.equal(Config.dict.rareChance.meta.default, 0.2)
  assert.equal(Config.dict.bubbleScale.meta.default, 1.0)
  assert.equal(Config.dict.bubbleStyle.meta.default, 'dark-pink')
  assert.equal(Config.dict.soundEnabled.meta.default, true)
  assert.equal(Config.dict.balanceEnabled.meta.default, true)
})

test('reducer maps full DSH session lifecycle with rich Chinese copy and approval alert', () => {
  const reducer = new CompanionReducer()
  const session = { header: { id: 's1', cwd: 'C:/proj/kuila' } }

  let msgs = reducer.handle(session, { type: 'turn/start', seq: 1 })
  assert.equal(msgs[0].state, CompanionState.THINKING)
  assert.ok(msgs[0].message.length > 4)

  msgs = reducer.handle(session, { type: 'tool/call', seq: 2, data: { name: 'edit_file', callId: 'c1' } })
  assert.equal(msgs[0].state, CompanionState.WORKING)
  assert.equal(msgs[0].stage, '修改阶段')

  // approval/asked emits BOTH WAITING state AND APPROVAL alert for sound chime
  msgs = reducer.handle(session, { type: 'approval/asked', seq: 3, data: { id: 'a1', toolName: 'run_shell' } })
  assert.equal(msgs[0].state, CompanionState.WAITING)
  assert.equal(msgs[1].kind, CompanionMessageKind.ALERT)
  assert.equal(msgs[1].alert, 'APPROVAL')

  msgs = reducer.handle(session, { type: 'approval/decided', seq: 4, data: { id: 'a1' } })
  assert.equal(msgs[0].state, CompanionState.WORKING)

  msgs = reducer.handle(session, { type: 'tool/result', seq: 5, data: { callId: 'c1', error: { code: 'E_FAIL' } } })
  assert.equal(msgs[0].kind, CompanionMessageKind.PULSE)
  assert.equal(msgs[0].state, CompanionState.ERROR)

  msgs = reducer.handle(session, { type: 'turn/end', seq: 6, data: { reason: { kind: 'completed' } } })
  assert.equal(msgs[0].kind, CompanionMessageKind.PULSE)
  assert.equal(msgs[0].state, CompanionState.SUCCESS)
})

test('DeepSeek balance parsers and Chinese summary formatter work for API key and account wallets', () => {
  const api = parseApiBalance({
    is_available: true,
    balance_infos: [{ currency: 'CNY', total_balance: '18.50', granted_balance: '5.00', topped_up_balance: '13.50' }],
  })
  assert.equal(api.available, true)
  assert.match(balanceSummary({ ...api, status: 'ready', source: 'api-key' }), /API余额.*18\.50/)

  const acct = parseAccountBalance({
    status: 'ready',
    value: [{ currency: 'CNY', balance: '20.25' }],
    bonusWallets: [{ currency: 'CNY', balance: '4.75' }],
  })
  assert.equal(acct.balances[0].total, '25.00')
  assert.match(balanceSummary({ ...acct, status: 'ready', source: 'account' }), /账户余额.*25\.00/)
})

test('headless helper handles BALANCE, bubbleStyle, rareChance, and SHUTDOWN', async () => {
  const pythonExe = process.env.DSH_DENIA_TEST_PYTHON || 'python'
  const helperScript = resolve(root, 'runtime', 'helper.py')
  const child = spawn(pythonExe, [helperScript, '--headless'], {
    cwd: root,
    stdio: ['pipe', 'pipe', 'pipe'],
    windowsHide: true,
  })

  const rl = createInterface({ input: child.stdout })
  const nextLine = () => new Promise((resolveLine, reject) => {
    const timer = setTimeout(() => reject(new Error('Timed out waiting for helper output')), 8000)
    rl.once('line', (line) => {
      clearTimeout(timer)
      resolveLine(JSON.parse(line))
    })
  })

  const ready = await nextLine()
  assert.equal(ready.kind, 'ready')
  assert.equal(ready.clips.length, 9)

  child.stdin.write(encodeMessage(createMessage(CompanionMessageKind.CONFIG, { rareChance: 1.0, bubbleStyle: 'sakura' })))
  child.stdin.write(encodeMessage(createMessage(CompanionMessageKind.BALANCE, { status: 'ready', summary: '账户余额 ¥25.00' })))
  child.stdin.write(encodeMessage(createMessage(CompanionMessageKind.STATE, { state: CompanionState.THINKING })))
  child.stdin.write(encodeMessage(createMessage(CompanionMessageKind.PING)))

  const pong = await nextLine()
  assert.equal(pong.kind, 'pong')
  assert.equal(pong.clip, 'lick_blink')
  assert.equal(pong.bubbleStyle, 'sakura')
  assert.equal(pong.balanceSummary, '账户余额 ¥25.00')

  child.stdin.write(encodeMessage(createMessage(CompanionMessageKind.SHUTDOWN, { reason: 'test-done' })))
  child.stdin.end()

  const exitCode = await new Promise((res) => child.once('exit', res))
  assert.equal(exitCode, 0)
})
