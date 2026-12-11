import {
  CompanionAlert,
  CompanionMessageKind,
  CompanionState,
  createMessage,
} from './protocol.js'
import {
  activityCopy,
  activityStage,
  statusCopy,
  taskCopy,
} from './status-copy.js'

const statePriority = Object.freeze({
  [CompanionState.WAITING]: 60,
  [CompanionState.ERROR]: 50,
  [CompanionState.WORKING]: 30,
  [CompanionState.THINKING]: 20,
  [CompanionState.IDLE]: 0,
  [CompanionState.DISCONNECTED]: -1,
})

function toolActivity(name) {
  const value = String(name || '').toLowerCase()
  if (/search|grep|find|glob|web|read|fetch|open/.test(value)) return 'searching'
  if (/write|edit|patch|replace|create|move|delete/.test(value)) return 'editing'
  if (/test|check|lint|build|verify/.test(value)) return 'testing'
  if (/shell|bash|exec|command|terminal|powershell/.test(value)) return 'commanding'
  return 'using-tool'
}

function toolCallIdOf(event, fallback = '') {
  const content = event?.data?.message?.content
  const contentCallId = Array.isArray(content)
    ? content.find((item) => item?.toolCallId)?.toolCallId
    : undefined
  return String(
    event?.data?.message?.source?.callId
    ?? contentCallId
    ?? event?.data?.message?.toolCallId
    ?? event?.data?.message?.callId
    ?? event?.data?.callId
    ?? fallback,
  )
}

function isUserQuestionTool(name) {
  const tokens = String(name || '').toLowerCase().split(/[^a-z0-9]+/u).filter(Boolean)
  const asks = new Set(['ask', 'asking', 'request', 'requests', 'requesting', 'require', 'prompt', 'needs', 'need'])
  const filler = new Set(['for', 'from', 'the', 'a', 'an'])
  const userWords = new Set(['user', 'human', 'me'])
  const nouns = new Set(['question', 'questions', 'input', 'answer', 'answers', 'decision', 'confirmation', 'approval', 'permission', 'consent', 'clarify', 'clarification'])

  const hasUserNoun = tokens.some((t, i) => userWords.has(t) && nouns.has(tokens[i + 1] ?? ''))
  const hasNounFromUser = tokens.some((t, i) => nouns.has(t) && tokens[i + 1] === 'from' && userWords.has(tokens[i + 2] ?? ''))
  const hasAsk = tokens.some((t, i) => {
    if (!asks.has(t)) return false
    let c = i + 1
    while (c < tokens.length && (filler.has(tokens[c]) || userWords.has(tokens[c]))) {
      if (userWords.has(tokens[c])) return !tokens[c + 1] || nouns.has(tokens[c + 1])
      c += 1
    }
    return c < tokens.length && nouns.has(tokens[c])
  })
  const submitsPlan = tokens.some((t, i) => t === 'exit' && tokens[i + 1] === 'plan' && tokens[i + 2] === 'mode')
  return hasUserNoun || hasNounFromUser || hasAsk || submitsPlan
}

function sessionIdOf(session) {
  return String(session?.header?.id ?? session?.id ?? 'unknown-session')
}

function isSubagent(session) {
  return session?.header?.origin === 'subagent' || Number(session?.header?.delegationDepth ?? 0) > 0
}

function projectNameOf(session, event) {
  const candidates = [
    event?.data?.projectName,
    session?.cwd,
    session?.context?.cwd,
    session?.header?.cwd,
    event?.data?.cwd,
    session?.title,
    session?.name,
  ]
  for (const raw of candidates) {
    const text = String(raw ?? '').trim()
    if (!text) continue
    const parts = text.split(/[\\/]/u).filter(Boolean)
    const name = (parts.length > 1 ? parts.at(-1) : text).replace(/\s+/gu, ' ').slice(0, 36)
    if (name) return name
  }
  return undefined
}

function progressOf(todos) {
  if (!Array.isArray(todos) || todos.length === 0) return undefined
  const completed = todos.filter((t) => ['completed', 'complete', 'done'].includes(t?.status)).length
  return { completed, total: todos.length }
}

function detailFor(record, stage = record.payload.stage) {
  const parts = []
  if (record.project) parts.push(record.project)
  if (record.progress?.total) parts.push(`${record.progress.completed}/${record.progress.total}`)
  if (record.task) parts.push(record.task)
  else if (stage) parts.push(stage)
  return parts.join(' · ') || stage || 'DSH'
}

function compareRecords(a, b) {
  const prio = (statePriority[b.state] ?? 0) - (statePriority[a.state] ?? 0)
  return prio || b.updatedAt - a.updatedAt || a.id.localeCompare(b.id)
}

export class CompanionReducer {
  constructor({ includeSubagents = false, maxSessions = 256 } = {}) {
    this.includeSubagents = includeSubagents
    this.maxSessions = maxSessions
    this.sessions = new Map()
    this.clock = 0
    this.outputSignature = undefined
  }

  setIncludeSubagents(value) {
    const next = value === true
    if (next === this.includeSubagents) return []
    this.includeSubagents = next
    if (!next) {
      for (const [id, rec] of this.sessions) {
        if (rec.subagent) this.sessions.delete(id)
      }
    }
    return this.#render()
  }

  handle(session, event) {
    if (!event || typeof event.type !== 'string') return []
    const subagent = isSubagent(session)
    if (!this.includeSubagents && subagent) return []

    const rec = this.#record(sessionIdOf(session))
    rec.subagent = subagent
    rec.project = projectNameOf(session, event) ?? rec.project

    switch (event.type) {
      case 'turn/start':
        rec.turnActive = true
        rec.openTools.clear()
        rec.waitingCallId = undefined
        rec.waitingApprovalId = undefined
        rec.task = undefined
        rec.progress = undefined
        this.#update(rec, CompanionState.THINKING, {
          phase: 'turn-start',
          stage: '准备阶段',
          message: statusCopy('preparing', event.seq),
        })
        return this.#render()

      case 'step/start':
      case 'assistant/chunk':
      case 'assistant/message':
        if (!rec.turnActive || rec.openTools.size > 0) return []
        if (rec.state === CompanionState.THINKING && rec.payload.phase === 'thinking') return []
        this.#update(rec, CompanionState.THINKING, {
          phase: 'thinking',
          stage: '分析阶段',
          message: statusCopy('thinking', event.seq),
        })
        return this.#render()

      case 'tool/call': {
        const callId = toolCallIdOf(event, `seq-${String(event.seq ?? '0')}`)
        const name = String(event.data?.name ?? event.data?.message?.name ?? 'tool')
        rec.openTools.set(callId, name)
        if (isUserQuestionTool(name)) {
          rec.waitingCallId = callId
          this.#update(rec, CompanionState.WAITING, {
            phase: 'user-question',
            stage: '等待确认',
            toolName: name,
            message: statusCopy('waiting', event.seq),
          })
          return this.#render()
        }
        const activity = toolActivity(name)
        this.#update(rec, CompanionState.WORKING, {
          phase: 'tool-call',
          activity,
          stage: activityStage(activity),
          toolName: name,
          message: activityCopy(activity, event.seq),
        })
        return this.#render()
      }

      case 'tool/result': {
        const callId = toolCallIdOf(event)
        if (callId) rec.openTools.delete(callId)
        if (callId && callId === rec.waitingCallId) rec.waitingCallId = undefined
        return this.#resumeAfterTool(rec, event)
      }

      case 'user/message': {
        if (!rec.waitingCallId) return []
        rec.openTools.delete(rec.waitingCallId)
        rec.waitingCallId = undefined
        return this.#resumeAfterTool(rec, event)
      }

      case 'approval/asked': {
        const id = String(event.data?.id ?? '')
        const toolName = String(event.data?.toolName ?? 'approval')
        const fresh = !(id && rec.waitingApprovalId === id && rec.state === CompanionState.WAITING)
        rec.waitingApprovalId = id
        this.#update(rec, CompanionState.WAITING, {
          phase: 'approval',
          stage: '等待审批',
          toolName,
          message: statusCopy('approval', event.seq),
        })
        const msgs = this.#render()
        if (fresh) {
          msgs.push(createMessage(CompanionMessageKind.ALERT, {
            alert: CompanionAlert.APPROVAL,
            sessionId: rec.id,
            toolName,
          }))
        }
        return msgs
      }

      case 'approval/decided': {
        const id = String(event.data?.id ?? '')
        if (!rec.waitingApprovalId || id !== rec.waitingApprovalId) return []
        rec.waitingApprovalId = undefined
        return this.#resumeAfterTool(rec, event)
      }

      case 'todo/write': {
        const todos = Array.isArray(event.data?.todos) ? event.data.todos : []
        const current = todos.find((t) => t?.status === 'in_progress') ?? todos.find((t) => t?.status === 'pending')
        const progress = progressOf(todos)
        if (!current?.content && !progress) return []
        rec.task = current?.content ? String(current.content).slice(0, 48) : rec.task
        rec.progress = progress
        rec.updatedAt = ++this.clock
        const sel = this.#select()
        if (sel.id !== rec.id) return this.#render(sel)
        return [createMessage(CompanionMessageKind.TASK, {
          sessionId: rec.id,
          task: rec.task,
          progress: rec.progress,
          project: rec.project,
          message: taskCopy(rec.task),
          detail: detailFor(rec, '执行阶段'),
        })]
      }

      case 'turn/end':
        return this.#turnEnd(rec, event)

      default:
        return []
    }
  }

  disposeSession(session) {
    const existed = this.sessions.delete(sessionIdOf(session))
    return existed ? this.#render() : []
  }

  #resumeAfterTool(rec, event) {
    if (rec.waitingCallId && rec.openTools.has(rec.waitingCallId)) return this.#render()
    const next = rec.openTools.size > 0 ? CompanionState.WORKING : CompanionState.THINKING
    const activity = next === CompanionState.WORKING ? toolActivity(rec.openTools.values().next().value) : undefined
    this.#update(rec, next, {
      phase: 'tool-result',
      activity,
      stage: activity ? activityStage(activity) : '整理阶段',
      message: activity ? activityCopy(activity, event.seq) : statusCopy('result', event.seq),
    })
    if (!event.data?.error) return this.#render()

    const sel = this.#select()
    if (sel.state === CompanionState.WAITING || sel.state === CompanionState.ERROR) {
      return this.#render(sel)
    }
    this.outputSignature = this.#sig(sel)
    return [createMessage(CompanionMessageKind.PULSE, {
      sessionId: rec.id,
      state: CompanionState.ERROR,
      ttlMs: 2600,
      resumeState: sel.state,
      resumeMessage: sel.payload.message,
      resumeDetail: detailFor(sel),
      message: statusCopy('toolError', event.seq),
      detail: detailFor(rec, '工具出错'),
    })]
  }

  #turnEnd(rec, event) {
    rec.turnActive = false
    rec.openTools.clear()
    rec.waitingCallId = undefined
    rec.waitingApprovalId = undefined
    const kind = String(event.data?.reason?.kind ?? 'completed')

    if (kind === 'blocked') {
      this.#update(rec, CompanionState.WAITING, {
        phase: 'turn-end',
        stage: '等待确认',
        message: statusCopy('waiting', event.seq),
      })
      return this.#render()
    }
    if (kind === 'aborted') {
      this.#update(rec, CompanionState.IDLE, {
        phase: 'turn-end',
        stage: '已停止',
        message: statusCopy('stopped', event.seq),
      })
      return this.#render()
    }
    if (kind !== 'completed') {
      this.#update(rec, CompanionState.ERROR, {
        phase: 'turn-end',
        stage: '需要处理',
        message: kind === 'max-tokens' ? statusCopy('limit', event.seq) : statusCopy('error', event.seq),
      })
      return this.#render()
    }

    this.#update(rec, CompanionState.IDLE, {
      phase: 'turn-end',
      stage: '已完成',
      message: statusCopy('idle', event.seq),
    })
    const sel = this.#select()
    if (sel.state === CompanionState.WAITING || sel.state === CompanionState.ERROR) {
      return this.#render(sel)
    }
    this.outputSignature = this.#sig(sel)
    return [createMessage(CompanionMessageKind.PULSE, {
      sessionId: rec.id,
      state: CompanionState.SUCCESS,
      ttlMs: 3600,
      resumeState: sel.state,
      resumeMessage: sel.payload.message,
      resumeDetail: detailFor(sel),
      message: statusCopy('success', event.seq),
      detail: detailFor(rec, '本轮已完成'),
    })]
  }

  #record(id) {
    let rec = this.sessions.get(id)
    if (rec) return rec
    rec = {
      id,
      state: CompanionState.IDLE,
      payload: { phase: 'created', stage: '待机中', message: statusCopy('idle') },
      turnActive: false,
      openTools: new Map(),
      waitingCallId: undefined,
      waitingApprovalId: undefined,
      task: undefined,
      progress: undefined,
      project: undefined,
      subagent: false,
      updatedAt: ++this.clock,
    }
    this.sessions.set(id, rec)
    if (this.sessions.size > this.maxSessions) {
      const oldest = [...this.sessions.values()].filter((r) => r !== rec).sort((a, b) => a.updatedAt - b.updatedAt)[0]
      if (oldest) this.sessions.delete(oldest.id)
    }
    return rec
  }

  #update(rec, state, payload) {
    rec.state = state
    rec.payload = payload
    rec.updatedAt = ++this.clock
  }

  #select() {
    const records = [...this.sessions.values()]
    if (records.length === 0) {
      return {
        id: 'dsh-host',
        state: CompanionState.IDLE,
        payload: { phase: 'no-session', stage: '待机中', message: statusCopy('idle') },
        updatedAt: ++this.clock,
      }
    }
    records.sort(compareRecords)
    return records[0]
  }

  #render(sel = this.#select()) {
    const sig = this.#sig(sel)
    if (sig === this.outputSignature) return []
    this.outputSignature = sig
    return [createMessage(CompanionMessageKind.STATE, {
      sessionId: sel.id,
      state: sel.state,
      ...sel.payload,
      task: sel.task,
      progress: sel.progress,
      project: sel.project,
      detail: detailFor(sel),
    })]
  }

  #sig(rec) {
    return [
      rec.id,
      rec.state,
      rec.payload.activity ?? '',
      rec.payload.toolName ?? '',
      rec.payload.message ?? '',
      rec.project ?? '',
      rec.task ?? '',
      rec.progress?.completed ?? '',
      rec.progress?.total ?? '',
    ].join('|')
  }
}

export { isUserQuestionTool, toolActivity }
