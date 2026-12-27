# CLAUDE.md — 项目指南

## 学习主线

- 面向多年 Java 后端经验、借助 AI 交付 Python 工程的 Staff Engineer。**精简讲解和练习量，不能精简知识点或用 Lab 取代教材。** 不恢复刷题模块。
- `README.md` 是入口，`SYLLABUS.md` 是 5 模块 33 章地图，`REVIEW.md` 是复习索引。`01_python_core` 到 `05_ai_framework` 各章 `tutorial.md` 是精简教材，`full.md` 是原讲义，`review.md` 及原 `.py` 作业和测试保留，均可按需查看。不要覆盖个人实现。
- 短版保留全部主题，明确是什么、何时用、如何选。`## 速查` 下用三列表格（写法、解决什么问题、例子或边界）。保留经典代码、一道有解法与输入输出的例题、Python 思维提示。自测和原题选做。每个 Python 围栏独立、离线、无密钥，打印可核对的结果。
- 工程 Lab 另放 `labs/projects/`，`labs/chNN.md` 为订单导读。`uv run python -m labs.workshop start|check|reference 项目标识`。默认 `uv run pytest` 验收参考实现，不改 `labs/work/`。批量加图最多四个 agent，每个只改一章；优先小图，复杂图先沟通。

## 静态站

- **只用浅色背景**。网页、代码、命令行示例、图表、截图、桌面窗口和后续新增内容一律浅底深字；不做深色切换、不跟随系统切暗。
- 兼容的短例在独立 Worker 中编辑运行；其他短例和 `file://` 显示实测输出。个人作业与项目在本地做，不把浏览器代码发给本机 Python 执行。阅读进度与项目独立，保留缩放。
- Web 实现只改 `web/`。构建脚本只读教材。内容变化 `cd web && bun run build:content`；Python 围栏变化必须先审阅，再用 `bun run examples` 采集本机输出并构建。交付 JSON、HTML 和静态资源。
- 入口 `web/index.html` 可双击；用相对路径和本地资源，兼容 GitHub Pages 子路径、离线与 Tauri。发布范围与命令见 `web/README.md`。

## 桌面版打包(Tauri)

- 结构:`web/src-tauri/`(tauri.conf.json / Cargo.toml / src/main.rs / capabilities / .cargo/config.toml / icons)。devUrl 端口 5188(静态文件服务,目录是 `web/`)。productName 用 ASCII `PythonLearning`(避免打包脚本非 ASCII 问题),窗口标题中文「Python 学习」。
- **前置**:rustup 装的 Rust(minimal profile,`~/.cargo/bin`;新终端自动生效,旧终端 `source ~/.cargo/env`)+ Xcode CLT。升级用 `rustup update`。
- **打包**:`cd web && bun run build:dmg`(= `tauri build`,先 `prepare-desktop.ts` 把静态页拷到 `desktop-dist/`)。产物:`src-tauri/target/release/bundle/macos/PythonLearning.app` 与 `bundle/dmg/PythonLearning_<ver>_aarch64.dmg`。改版本号:tauri.conf.json 的 `version`。
- **代理坑**:cargo 会回退读 git 全局 `http.proxy`(本机指向 127.0.0.1:8118,常不开)→ 已在 `web/src-tauri/.cargo/config.toml` 设 `http.proxy = ""` 项目级绕过(布尔 false 这版 cargo 不收,必须空字符串)。
- 前端是多页静态 HTML(相对路径),`tauri://` 下不用 history 路由。进度勾选走 WebView 自带 localStorage。
- 网站与桌面版都使用同一套静态页面。实验、pytest 和可选模型调用只在本地仓库运行。
