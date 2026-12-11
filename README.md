# 娅娅原生桌面桌宠套件 (`dsh/antigravity/codex-denia-cat`)

在桌面上陪伴你使用 **DeepSeek Harness (DSH)**、**Antigravity（反重力）** 与 **OpenAI Codex（Desktop / CLI）** 的独立无边框透明置顶 **娅娅（Yaya）** 桌宠套件。三端共享同一套高精度透明动画与提示音素材，可根据各自 AI 助手的实时会话状态切换动画、中文状态气泡、提示音，并展示宿主原生的余额或配额信息。

> **三端独立运行、支持同屏共存**：DSH、Antigravity 与 Codex 分别使用独立的守护进程、布局位置文件与外观设置，互不干扰；你可以单独启用其中任意一个，也可以同时在桌面上开启多只娅娅并排陪伴。

---

## 状态动画预览

共包含 **9 套统一规格（`512 × 512`、`24 fps`）透明动画**，以下为全部状态的动图预览：

<table>
  <tr>
    <td align="center" width="33%">
      <img src="docs/previews/idle.webp" width="180" alt="待机 idle" /><br />
      <strong>待机（<code>idle</code>）</strong><br />
      <sub>正面轻呼吸与眨眼常驻</sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/previews/thinking.webp" width="180" alt="思考中 thinking" /><br />
      <strong>思考中（<code>thinking</code>）</strong><br />
      <sub>模型推理 / 规划思路</sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/previews/working.webp" width="180" alt="工作中 working" /><br />
      <strong>工作中（<code>working</code>）</strong><br />
      <sub>检索 / 写代码 / 执行命令 / 跑测试</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <img src="docs/previews/waiting.webp" width="180" alt="等待确认 waiting" /><br />
      <strong>等待确认（<code>waiting</code>）</strong><br />
      <sub>等待用户审批或输入决策</sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/previews/done.webp" width="180" alt="任务完成 done" /><br />
      <strong>任务完成（<code>done</code>）</strong><br />
      <sub>本轮任务顺利收工庆祝</sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/previews/error.webp" width="180" alt="出错提醒 error" /><br />
      <strong>遇到错误（<code>error</code>）</strong><br />
      <sub>工具调用异常或回合出错</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <img src="docs/previews/dragging.webp" width="180" alt="拖拽拎起 dragging" /><br />
      <strong>拖拽移动（<code>dragging</code>）</strong><br />
      <sub>鼠标按住拎起调整屏幕位置</sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/previews/idle_look.webp" width="180" alt="左右张望 idle_look" /><br />
      <strong>待机张望（<code>idle_look</code>）</strong><br />
      <sub>空闲 15~20 秒自动触发微动作</sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/previews/lick_blink.webp" width="180" alt="舔手彩蛋 lick_blink" /><br />
      <strong>舔手彩蛋（<code>lick_blink</code>）</strong><br />
      <sub>待机随机触发 / 切换状态概率彩蛋</sub>
    </td>
  </tr>
</table>

---

## 三端支持一览

| 维度 | DeepSeek Harness (DSH) | Antigravity（反重力） | OpenAI Codex（Desktop / CLI） |
| :--- | :--- | :--- | :--- |
| **所在目录** | `src/`、`runtime/` | `antigravity/` | `codex/` |
| **接入方式** | DSH 原生插件（`.tgz` 安装） | 全局插件生命周期 Hook（`~/.gemini/config/plugins/yaya-desktop-pet`） | 生命周期 Hook（`~/.codex/hooks.json`）+ `rollout JSONL` 实时日志监听双通道 |
| **实时状态同步** | 思考、查找、修改、执行、测试、等待审批、完成、报错 | 思考、浏览、编辑、检索、执行命令、测试、工具异常、完成、达到上限 | 思考、推理、浏览、编辑、检索、执行命令、测试、等待确认、完成、报错 |
| **气泡底部数据** | **DeepSeek 账户 / API 余额**（CNY/USD） | **Antigravity 上下文剩余 %** 与已用 Token 数 | **Codex 真实剩余配额**（5h / 7天窗口剩余 % / Unlimited / 点数） |
| **安装依赖** | Windows Release `.tgz` 开箱即用；源码需 `PySide6` | Python 3.10+ & `PySide6` | Python 3.10+ & `PySide6` |
| **配置与位置存储** | DSH 插件配置页 + 本地布局文件 | `%LOCALAPPDATA%\yaya-pet-antigravity` | `%LOCALAPPDATA%\yaya-pet-codex` |

---

## 共同功能特性

- **9 套统一规格透明动画**（`512 × 512`、`24 fps` 透明 WebP 序列帧，头身比例、发色与落地基线统一，发饰无闪烁）：
  - 常驻与任务状态：`idle`（正面眨眼轻呼吸）、`thinking`、`working`、`waiting`、`done`、`error`、`dragging`；
  - 待机随机微动作：持续空闲 **`15 ~ 20 秒`** 后自动随机触发 `idle_look`（左右张望）或 `lick_blink`（舔手），新任务到来立即打断；
  - 舔手状态彩蛋：切换其他状态时默认以 **20%** 概率替换为「舔手」（拖拽除外），概率可在右键菜单或设置页实时调整。
- **分场景中文状态气泡**：针对不同宿主与工具阶段提供专属娅娅中文文案，一眼看清 AI 正在思考、查文件、改代码、跑测试还是等你确认。
- **点击摸头互动**：轻点娅娅头部触发柔和弹跳动画与飘起爱心特效（静音、不打断当前状态气泡）。
- **柔和提示音**：内置 3 种 WAV 提示音（任务完成、出错、等待确认/审批），支持右键或配置页开关。
- **外观与交互高度可调**：支持 4 套气泡皮肤（**暗夜粉边 / 奶油白 / 樱花粉雾 / 极简微透**）、`35% ~ 140%` 角色缩放、`80% ~ 130%` 气泡缩放，以及常驻 / 仅忙碌时 / 隐藏气泡模式；拖拽位置自动持久化保存。

---

## 一、DeepSeek Harness (DSH) 桌宠插件

> **开箱即用**：Windows x64 用户直接下载 [Releases](https://github.com/denialemon/dsh-antigravity-codex-denia-cat/releases) 中的 `.tgz` 安装包即可，无需安装 Python 或额外依赖。

### 安装方法

#### 方式 1：通过 DeepSeek Harness 桌面端安装（推荐）

1. 如曾安装旧版 `dsh-kuila-pet` / `dsh-Denia-cat` 或其他桌宠插件（如 `dsh-dafeiyu`），建议先在插件页卸载旧版或停用冲突插件。
2. 前往本仓库 [Releases 页面](https://github.com/denialemon/dsh-antigravity-codex-denia-cat/releases/latest) 下载 `dsh-Denia-cat-0.2.2.tgz` 到本地（也可直接复制该 `.tgz` 的下载链接）。
3. 打开 **DeepSeek Harness** → 左侧 **插件** → **添加插件**。
4. 输入下载好的 `.tgz` 本地完整路径（或 Release 直链），点击安装并 **立即启用**。
5. 若未立即生效，重启一次 DSH 即可看到娅娅出现在桌面上。

#### 方式 2：通过 DSH 命令行安装

```bash
dsh plugin add https://github.com/denialemon/dsh-antigravity-codex-denia-cat/releases/download/v0.2.2/dsh-Denia-cat-0.2.2.tgz
```

或先下载到本地后安装：

```bash
dsh plugin add ./dsh-Denia-cat-0.2.2.tgz
```

*(如使用 WebUI 模式，请按实际 profile 传入参数，例如 `dsh plugin --profile web add ...`，安装后重启 DSH 服务。)*

### DSH 插件配置项

可在 DSH 插件设置页实时修改以下参数（部分选项同步支持右键菜单）：

| 配置项 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `enabled` | `true` | 启用/关闭娅娅独立桌面桌宠 |
| `scale` | `0.7` | 角色缩放比例（`0.35 ~ 1.4`） |
| `bubbleScale` | `1.0` | 状态气泡缩放比例（`0.8 ~ 1.3`） |
| `bubbleStyle` | `dark-pink` | 气泡皮肤：`dark-pink`（暗夜粉边）、`cream-light`（奶油白）、`sakura`（樱花粉雾）、`glass`（极简微透） |
| `bubbleMode` | `always` | 气泡显示模式：`always`（常驻）、`active`（仅忙碌/提示时）、`hidden`（隐藏） |
| `rareChance` | `0.2` | 切换状态时以「舔手」彩蛋替换的概率（`0 ~ 1`） |
| `soundEnabled` | `true` | 启用提示音总开关 |
| `soundStates` | `["SUCCESS", "ERROR", "APPROVAL"]` | 播放提示音的任务场景（完成 / 出错 / 等待审批） |
| `balanceEnabled` | `true` | 在气泡底部显示 DeepSeek 余额 |
| `balanceSource` | `auto` | 余额查询来源：`auto`（自动）、`api-key`、`account` |
| `reducedMotion` | `false` | 减少动态（固定姿势，仅更新气泡与余额） |
| `includeSubagents` | `false` | 是否允许子 Agent 事件驱动桌宠状态 |
| `clientTarget` | `auto` | 右键菜单“打开 DSH”的目标客户端：`auto` / `desktop` / `web` |

---

## 二、Antigravity（反重力）桌宠插件

### 项目说明

`antigravity/` 目录提供面向 **Google Antigravity（反重力）** 的独立桌宠插件，核心由三部分组成：

1. **轻量非阻塞 Hook 客户端（`antigravity/scripts/pet_hook.py`）**：注册到 Antigravity 的 `SessionStart`、`PreInvocation`、`PostToolUse`、`PostInvocation`、`Stop` 生命周期钩子，通过本地环回 TCP（带随机鉴权 Token）毫秒级上报事件，不阻塞对话执行；若守护进程未启动会自动拉起（若你刚刚手动关闭桌宠，在 10 分钟冷却期内不会频繁重弹）。
2. **Antigravity 专属守护进程（`antigravity/scripts/pet_daemon.py`）**：
   - 自动按工具类型细化状态与气泡文案（浏览检索、修改代码、查找线索、运行测试、执行命令等）；
   - 区分 `Stop` 结束原因（顺利完成脉冲、出错提醒、用户主动暂停、达到 Token/调用上限等待接手）；
   - 每 5 秒自动追踪当前或最新会话的 `~/.gemini/antigravity/brain/<conversationId>/.system_generated/logs/transcript.jsonl`，在气泡底部实时显示 **Antigravity 上下文剩余百分比与已用 Token 数**；
   - 空闲看门狗（120 秒无新事件自动回落待机状态）。
3. **原生透明渲染进程（`antigravity/scripts/pet_helper.py`）**：复用同一套 PySide6 无边框透明置顶渲染引擎与 `animation_model.py` 状态机，支持右键调整大小、气泡样式、舔手概率、提示音及开关/刷新 Antigravity 用量显示。

### 安装方法（Windows 推荐一键脚本）

1. 克隆本仓库并安装 Python 依赖（Python 3.10+）：
   ```powershell
   git clone https://github.com/denialemon/dsh-antigravity-codex-denia-cat.git
   cd dsh-antigravity-codex-denia-cat
   pip install PySide6
   ```
2. 运行 Antigravity 一键安装脚本：
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\antigravity\install.ps1
   ```
   安装脚本会自动探测带 `PySide6` 的 Python 解释器，并将插件安装到 `~/.gemini/config/plugins/yaya-desktop-pet`，同时生成对应的 `hooks.json` 与 `pet_config.json`。
3. **重启 Antigravity**（或新开一个对话会话），即可自动同步生命周期状态。

**可选安装参数**：
- `-PythonPath "C:\path\to\python.exe"`：手动指定安装有 `PySide6` 的 Python 路径；
- `-CopyAssets`：将共享 `assets/` 一并复制到插件目录中（适合安装后打算移动或删除本仓库目录的用户）；
- `-NoStart`：仅完成安装和 Hook 写入，不立即启动桌宠窗口。

### 使用与管理

- **手动启动 / 停止**：
  ```powershell
  # 启动 Antigravity 娅娅
  powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.gemini\config\plugins\yaya-desktop-pet\scripts\start_pet.ps1"

  # 停止 Antigravity 娅娅
  powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.gemini\config\plugins\yaya-desktop-pet\scripts\stop_pet.ps1"
  ```
- **右键菜单配置**：在桌宠上单击右键即可调节角色大小、气泡样式/大小/模式、舔手彩蛋概率、提示音、开关或手动刷新 **Antigravity 用量**，以及退出桌宠；所有配置自动保存在 `%LOCALAPPDATA%\yaya-pet-antigravity\settings.json`。
- **一键卸载**：
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File .\antigravity\uninstall.ps1
  ```
- **macOS / Linux 手动安装参考**：将 `antigravity/plugin.json` 与 `antigravity/scripts/` 复制到 `~/.gemini/config/plugins/yaya-desktop-pet/`，参考 `antigravity/hooks.template.json` 填入本机 Python 与脚本路径生成 `hooks.json`，并创建 `pet_config.json`（指定 `assetsDir` 与 `python`）或设置环境变量 `YAYA_ASSETS_DIR`。

---

## 三、OpenAI Codex 桌宠扩展

### 项目说明

`codex/` 目录提供面向 **OpenAI Codex（同时兼容 Codex Desktop 与 Codex CLI）** 的独立桌宠，特点如下：

1. **Hook + Rollout 日志双通道驱动（`codex/scripts/pet_daemon.py`）**：
   - **Hook 通道**：将 `SessionStart`、`UserPromptSubmit`、`PreToolUse`、`PostToolUse`、`Stop` 安全合并写入 `~/.codex/hooks.json`，即时感知提示词提交、工具调用前审批/执行、工具结果与回合结束；
   - **实时 Rollout JSONL 监听通道**：每 `0.35 秒` 增量追踪 `~/.codex/sessions/**/*.jsonl` 中的 `task_started`、`reasoning`、`function_call` / `custom_tool_call` / `web_search_call`、`task_complete`、`turn_aborted` 事件——即使在仅写会话日志的 Codex Desktop 场景下，也能实时同步娅娅的思考、搜索、改代码、跑测试、完成等全流程动画！
2. **真实 Codex 剩余配额显示**：直接解析本地会话事件中的 `token_count` / `rate_limits` 数据，在气泡底部实时展示剩余配额（例如 `Codex 剩余 5h 92% · 7天 81%`、`Unlimited` 或剩余点数），无需额外 API Key。
3. **默认错位排版**：默认水平偏移 `-270px`，与 Antigravity / DSH 桌宠同时开启时自动并排显示不遮挡，拖拽后同样独立记住各自位置（存放在 `%LOCALAPPDATA%\yaya-pet-codex\layout.json`）。
4. **Windows 无黑框静默启动**：安装时自动生成 `~/.codex/yaya-desktop-pet/启动Codex娅娅.vbs`，双击即可后台拉起 Codex 娅娅（也可通过参数一键创建桌面快捷方式）。

### 安装方法（Windows 推荐一键脚本）

1. 若尚未克隆仓库或安装 `PySide6`，先执行：
   ```powershell
   git clone https://github.com/denialemon/dsh-antigravity-codex-denia-cat.git
   cd dsh-antigravity-codex-denia-cat
   pip install PySide6
   ```
2. 运行 Codex 一键安装脚本：
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\codex\install.ps1
   ```
   若希望同时在桌面生成静默启动快捷方式，可加上 `-CreateDesktopShortcut`：
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\codex\install.ps1 -CreateDesktopShortcut
   ```
   安装脚本会自动：
   - 复制脚本到 `~/.codex/yaya-desktop-pet/scripts/` 并写入 `pet_config.json`；
   - **安全合并** 5 个生命周期 Hook 到 `~/.codex/hooks.json`（保留你已有的其他 Hook 配置）；
   - 生成无黑框静默启动脚本 `~/.codex/yaya-desktop-pet/启动Codex娅娅.vbs`。

**可选安装参数**：
- `-PythonPath "C:\path\to\python.exe"`：手动指定安装有 `PySide6` 的 Python 路径；
- `-CopyAssets`：复制共享 `assets/` 到 `~/.codex/yaya-desktop-pet/assets`；
- `-CreateDesktopShortcut`：在桌面创建 `启动Codex娅娅.lnk`；
- `-NoStart`：安装后不立即启动桌宠。

### 使用与管理

- **日常启动**：
  - 使用 **Codex CLI**（启用 Hook）时，新会话会自动唤醒娅娅；
  - 使用 **Codex Desktop** 时，双击 `~/.codex/yaya-desktop-pet/启动Codex娅娅.vbs`（或桌面快捷方式）即可后台常驻并自动监听最新会话。
- **命令行手动启停**：
  ```powershell
  # 启动 Codex 娅娅
  powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.codex\yaya-desktop-pet\scripts\start_pet.ps1"

  # 停止 Codex 娅娅
  powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.codex\yaya-desktop-pet\scripts\stop_pet.ps1"
  ```
- **右键菜单配置**：支持实时调整缩放、气泡样式/模式、舔手概率、提示音、开关或手动刷新 **Codex 用量剩余**，配置保存在 `%LOCALAPPDATA%\yaya-pet-codex\settings.json`。
- **一键卸载**（自动停止进程、仅移除 `~/.codex/hooks.json` 中的桌宠条目并删除安装目录）：
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File .\codex\uninstall.ps1
  ```
- **macOS / Linux 手动安装参考**：将 `codex/scripts/` 复制到 `~/.codex/yaya-desktop-pet/scripts/`，参考 `codex/hooks.template.json` 将条目合并进 `~/.codex/hooks.json`，并配置 `pet_config.json` 或环境变量 `YAYA_ASSETS_DIR`。

---

## 日常交互速查（三端通用）

- **拖拽移动**：按住娅娅拖动即可调整屏幕位置，各宿主位置独立保存。
- **摸头互动**：轻点娅娅头部触发弹跳与飘起爱心特效。
- **右键菜单**：快捷调整角色大小、气泡皮肤 / 大小 / 显示模式、舔手彩蛋概率、提示音开关、手动刷新余额或用量，以及关闭桌宠。

---

## 项目目录结构

```text
dsh-antigravity-codex-denia-cat/
├── assets/                          # 三端共享资源：9 套 512x512 透明 WebP 序列帧、pet-manifest.json 与 3 种 WAV 提示音
├── docs/previews/                   # README 展示用的 9 种状态透明动图预览（WebP）
├── src/                             # DSH 插件主逻辑（事件归约、DeepSeek 余额查询、设置同步、进程通信）
├── runtime/                         # DSH PySide6 原生透明置顶桌宠窗口与动画状态机
├── antigravity/                     # Antigravity（反重力）独立桌宠插件
│   ├── plugin.json                  # Antigravity 插件元信息
│   ├── hooks.template.json          # 生命周期 Hook 模板
│   ├── install.ps1 / uninstall.ps1  # Windows 一键安装与卸载脚本
│   └── scripts/                     # pet_hook.py、pet_daemon.py、pet_helper.py、animation_model.py 及启停脚本
├── codex/                           # OpenAI Codex 独立桌宠扩展
│   ├── hooks.template.json          # Codex Hook 配置模板
│   ├── install.ps1 / uninstall.ps1  # Windows 一键安装（含 hooks.json 安全合并）与卸载脚本
│   └── scripts/                     # pet_hook.py、pet_daemon.py、pet_helper.py、animation_model.py 及启停脚本
├── scripts/                         # DSH Windows helper 打包脚本与提示音生成脚本
├── test/                            # 单元测试
├── cordis.patch.yml                 # DSH bundle 插件默认配置补丁
├── requirements.txt                 # Python 运行与打包依赖（PySide6 / PyInstaller）
└── package.json                     # DSH 插件元信息与打包清单
```

---

## 开发者指南（源码预览、测试与打包）

### 独立桌面预览（无需启动任何宿主）

使用源码运行预览（需已安装 `PySide6`）：

```bash
python runtime/helper.py --standalone
```

若已在本地编译 Windows helper：

```powershell
.\runtime\bin\win32-x64\dsh-Denia-cat-helper.exe --standalone
```

### 运行测试

需要 Node.js `>= 22.0.0` 与 Python 3.10+：

```bash
npm test
python -m unittest discover -s test -p "test_*.py"
```

### 构建 DSH Windows 独立可执行文件与 `.tgz` 插件包

```powershell
pip install -r requirements.txt
npm run build:helper:windows
npm pack
```

打包后会生成 `dsh-Denia-cat-<version>.tgz`（仅包含 DSH 插件所需文件，不影响 DSH 安装兼容性），可直接用于 DSH 安装或上传到 GitHub Releases。

---

## License

[MIT](./LICENSE)
