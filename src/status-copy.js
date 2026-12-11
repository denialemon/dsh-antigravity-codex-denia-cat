const COPY = Object.freeze({
  idle: [
    '娅娅在桌面上乖乖等你哦～',
    '现在暂时没任务呢，陪你发会儿呆～',
    '发个新任务给娅娅吧～',
  ],
  preparing: [
    '收到！新任务正在梳理思路哦～',
    '让我先看看项目情况呢～',
    '正在理清接下来要做什么呀～',
  ],
  thinking: [
    '正在认真想下一步怎么做呢…',
    '小脑瓜高速运转梳理思路中～',
    '让我仔细琢磨一下这个方案呢…',
  ],
  searching: [
    '正在项目里帮你翻找相关内容呢～',
    '仔细检索代码和资料中哦～',
    '正在查看相关文件找线索呢～',
  ],
  editing: [
    '敲敲打打修改代码中哦～',
    '正在把改动稳稳写进去呢～',
    '正在认真调整这部分实现呢～',
  ],
  testing: [
    '正在跑测试检查结果呢～',
    '认真验证改动有没有问题哦～',
    '检查一遍确保万无一失呢～',
  ],
  commanding: [
    '终端跑起来啦，正在执行命令哦～',
    '正在运行项目命令，盯紧输出中～',
    '看看命令执行得怎么样呢～',
  ],
  working: [
    '娅娅正在努力干活中哦～',
    '这一步正在认真处理呢～',
    '继续推进任务中，马上就好～',
  ],
  result: [
    '这一步搞定啦，整理刚才的结果中～',
    '正在汇总结果并确认下一步呢～',
    '看看工具返回了什么好东西哦～',
  ],
  waiting: [
    '这里需要你确认一下后续哦～',
    '轮到你来决定下一步啦，等你回复～',
    '在桶里乖乖等你给指令呢～',
  ],
  approval: [
    '有个权限操作需要你审批一下哦～',
    '等你点一下批准就能继续干活啦～',
    '这里在等你的审批确认呢～',
  ],
  success: [
    '搞定啦！本轮任务顺利完成咯～',
    '耶～这次的任务全部完成啦！',
    '完美收工！快夸夸娅娅呀～',
  ],
  toolError: [
    '呜，刚才这一步好像没跑通呢…',
    '工具遇到一点小状况，正在想办法～',
    '这里卡了一下，让我处理看看哦…',
  ],
  error: [
    '呜呜，任务出错啦，快回来看看～',
    '遇到一点问题没跑完，需要你帮忙啦…',
    '这里出错了呢，娅娅在等你处理哦…',
  ],
  stopped: [
    '任务已经停下来啦，休息一下～',
    '这次任务先停在这里哦～',
  ],
  limit: [
    '内容有点多到上限啦，需要你接手哦～',
    '本轮输出已达上限咯～',
  ],
})

function seedNumber(seed) {
  const num = Number(seed)
  if (Number.isFinite(num)) return Math.abs(Math.trunc(num))
  return [...String(seed ?? '')].reduce((acc, ch) => acc + ch.codePointAt(0), 0)
}

export function statusCopy(group, seed = 0) {
  const variants = COPY[group] ?? COPY.working
  return variants[seedNumber(seed) % variants.length]
}

export function activityCopy(activity, seed = 0) {
  return statusCopy(
    {
      searching: 'searching',
      editing: 'editing',
      testing: 'testing',
      commanding: 'commanding',
    }[activity] ?? 'working',
    seed,
  )
}

export function activityStage(activity) {
  return {
    searching: '查找阶段',
    editing: '修改阶段',
    testing: '验证阶段',
    commanding: '执行阶段',
  }[activity] ?? '处理阶段'
}

export function taskCopy(task) {
  const value = String(task ?? '').trim().replace(/[。！？.!?]+$/u, '')
  if (!value) return statusCopy('working')
  if (/^(正在|继续)/u.test(value)) return `${value}呢`
  if (/^(准备|检查|验证|修改|修复|测试|构建|整理|分析|梳理|查找|搜索|读取|实现)/u.test(value)) {
    return `正在${value}呢`
  }
  return `正在处理「${value}」呢`
}

export { COPY as statusCopyLibrary }
