# DSH 娅娅原生桌面桌宠插件 (`dsh-Denia-cat`)

在桌面上陪伴你使用 **DeepSeek Harness (DSH)** 的独立无边框透明置顶娅娅（Yaya）桌宠插件，可根据 DSH 会话状态实时切换动画、中文状态气泡、提示音并展示 DeepSeek 账户余额。

> **开箱即用**：Windows x64 用户直接下载 [Releases](https://github.com/denialemon/dsh-Denia-cat/releases) 中的 `.tgz` 安装包即可，无需安装 Python 或额外依赖。

---

## 功能特性

- **9 套统一规格透明动画**（`512 × 512`、`24 fps` 透明 WebP 序列帧，头身比例、发色与落地基线统一，发饰无闪烁）：
  - 常驻与任务状态：`idle`（正面眨眼轻呼吸）、`thinking`、`working`、`waiting`、`done`、`error`、`dragging`；
  - 待机随机微动作：持续空闲 **`15 ~ 20 秒`** 后自动随机触发 `idle_look`（左右张望）或 `lick_blink`（舔手），新任务到来立即打断；
  - 舔手状态彩蛋：切换其他 DSH 状态时默认以 **20%** 概率替换为「舔手」（拖拽除外），概率可在设置页或右键菜单实时调整。
- **丰富的分状态中文气泡文案**：覆盖待机、准备、思考、查找、修改、执行、测试、等待确认、等待审批、完成、报错、拖拽、张望、舔手等场景，均有专属娅娅文案。
- **点击摸头互动**：轻点娅娅头部触发柔和弹跳动画与飘起爱心特效（静音、不打断当前状态气泡）。
- **任务提示音**：内置 3 种柔和 WAV 提示音（对话完成、工具/回合出错、等待审批），支持总开关与分场景开关。
- **DeepSeek 余额显示**：自动读取 DSH 中已配置的 DeepSeek API Key 或已登录账户余额（CNY/USD），定时自动刷新并显示在气泡底部，支持右键一键手动刷新。
- **外观与交互高度可调**：支持 4 套气泡皮肤（**暗夜粉边 / 奶油白 / 樱花粉雾 / 极简微透**）、`35% ~ 140%` 角色缩放、`80% ~ 130%` 气泡缩放，以及常驻 / 仅忙碌时 / 隐藏气泡模式。

---

## 安装方法

### 方式一：通过 DeepSeek Harness 桌面端安装（推荐）

1. 如曾安装旧版 `dsh-kuila-pet` / `dsh-Denia-cat` 或其他桌宠插件（如 `dsh-dafeiyu`），建议先在插件页卸载旧版或停用冲突插件。
2. 前往本仓库 [Releases 页面](https://github.com/denialemon/dsh-Denia-cat/releases/latest) 下载 `dsh-Denia-cat-0.2.2.tgz` 到本地（也可直接复制该 `.tgz` 的下载链接）。
3. 打开 **DeepSeek Harness** → 左侧 **插件** → **添加插件**。
4. 输入下载好的 `.tgz` 本地完整路径（或 Release 直链），点击安装并 **立即启用**。
5. 若未立即生效，重启一次 DSH 即可看到娅娅出现在桌面上。

### 方式二：通过 DSH 命令行安装

可以直接使用 GitHub Release 直链安装：

```bash
dsh plugin add https://github.com/denialemon/dsh-Denia-cat/releases/download/v0.2.2/dsh-Denia-cat-0.2.2.tgz
```

或先下载到本地后安装：

```bash
dsh plugin add ./dsh-Denia-cat-0.2.2.tgz
```

*(如使用 WebUI 模式，请按实际 profile 传入参数，例如 `dsh plugin --profile web add ...`，安装后重启 DSH 服务。)*

---

## 使用与配置说明

### 日常交互
- **拖拽移动**：按住娅娅拖动即可调整屏幕位置，位置会自动保存。
- **摸头互动**：轻点娅娅头部触发弹跳与爱心特效。
- **右键菜单**：在桌宠上单击右键可快捷调整角色大小、气泡样式/大小/模式、舔手概率、提示音、手动刷新余额，以及一键打开 DSH。

### 插件配置项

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

## 系统与平台支持

- **Windows (x64)**：Release 中的 `.tgz` 已内置独立的 `dsh-Denia-cat-helper.exe`（PyInstaller 打包）与 Node 依赖，**开箱即用**。
- **macOS / Linux（或源码运行）**：插件会自动回退调用系统 Python（可通过环境变量 `DSH_DENIA_PYTHON` 指定解释器），提前安装依赖即可：
  ```bash
  pip install -r requirements.txt
  ```

---

## 开发者指南（从源码运行与打包）

### 项目目录结构

```text
dsh-Denia-cat/
├── src/                  # DSH 插件主逻辑（事件归约、余额查询、设置同步、进程通信）
├── runtime/              # PySide6 原生透明置顶桌宠窗口与动画状态机
├── assets/               # 9 套 512x512 透明 WebP 序列帧、清单文件与提示音 WAV
├── scripts/              # Windows helper 打包脚本与提示音生成脚本
├── test/                 # 单元测试
├── cordis.patch.yml      # DSH bundle 插件默认配置补丁
├── requirements.txt      # Python 运行与打包依赖（PySide6 / PyInstaller）
└── package.json          # 插件元信息与打包清单
```

### 独立桌面预览（无需启动 DSH）

使用源码运行预览（需已安装 `PySide6`）：

```bash
python runtime/helper.py --standalone
```

若已在本地编译 Windows helper：

```powershell
.\runtime\bin\win32-x64\dsh-Denia-cat-helper.exe --standalone
```

### 运行测试

需要 Node.js `>= 22.0.0`：

```bash
npm test
```

### 构建 Windows 独立可执行文件与 `.tgz` 插件包

```powershell
pip install -r requirements.txt
npm run build:helper:windows
npm pack
```

打包后会生成 `dsh-Denia-cat-<version>.tgz`，可直接用于 DSH 安装或上传到 GitHub Releases。

---

## License

[MIT](./LICENSE)
