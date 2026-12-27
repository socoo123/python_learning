# Python 工程手册 · 浏览器版

双击 `启动学习站.command`，或在 `web/` 下执行 `python3 -m http.server 5188 --bind 127.0.0.1` 后打开 <http://127.0.0.1:5188>。双击 `index.html` 可以阅读和搜索，不启动浏览器解释器。

- **教材**：5 个模块、33 章。短版用于学习和查表；原讲义可按小节进入。自测、原作业和复习卡选用。进度存在浏览器 `py-learn:handbook:v1`；读取旧记录时不覆盖旧作业。缩放支持页头按钮和 ⌘/Ctrl 加减、0 重置。
- **函数速查**：按写法和用途搜索，空格分词，可限定模块。点第一列定位回教材表格行。
- **桌面阅读**：右侧目录跟随阅读位置。代码和输出按内容展开，过长的行在屏幕内换行，不改变复制的源码。点目录中的「演示」跳到带图的例题，用左右键单步、空格播放或暂停、Home/End 跳到首尾。图示解释的是教材原始输入，编辑时隐藏，点「还原」可回到图解。
- **运行 Python**：精简版中兼容的示例在独立 Worker 运行，可编辑、停止和还原。第一次按运行才加载站内解释器；每次使用独立环境，不保留变量或文件。仅运行自己信任的代码，不在浏览器粘贴密钥。第三方依赖、完整服务或系统调用请在本机执行；网页保留短版示例真实输出。
- **实战 Lab**：项目验收在仓库本地进行，浏览器不执行本机 shell。课程、代码、图表与桌面窗口统一用浅底深字。

## 更新内容

在 `web/` 运行：

- 改教材或项目说明：`bun run build:content`，只读取源文档。改模板：`bun run render`。
- 静态插图：在 `diagrams/` 改 D2 源图，使用共用的 `styles/handbook.d2` 浅色样式（主题 0，默认 ELK，部分图改用 Dagre 或 TALA）。安装 D2 0.9 后用 `bun run diagrams ch01` 单独生成，或用 `bun run diagrams` 全量生成，最后 `bun run render`。日常阅读不需要 D2。
- 分步图解：`assets/js/traces/` 每章用原代码中的语句定位，图与代码共用一套步骤。改动对应例题时同时核对动画输入、代码定位和结束状态。
- 精简版 Python 代码有变化：先审阅，再用 `bun run examples`。这会用本机 Python 逐段执行短版示例、记录标准输出并同步页面。**仅对信任的版本运行**，临时目录不是安全沙箱。不会执行原讲义、个人作业或附加项目中的代码。
- 保留 `src/content/`、`index.html`、`modules/`、`chapters/` 和 `assets/`。单独分发时不需要课程源文件。GitHub Actions 将静态页面、`.nojekyll` 和资源发布到 Pages；桌面版用 `bun run build:dmg` 重打包。

## 浏览器运行时

`assets/js/vendor/pyodide/` 包含未修改的 [Pyodide 314.0.8](https://github.com/pyodide/pyodide/tree/314.0.8) 核心文件，来自同版本 npm 分发包，按 [MPL 2.0](assets/js/vendor/pyodide/LICENSE) 发布。内置 Python 的[许可](assets/js/vendor/pyodide/LICENSE.python)及[源码](https://github.com/python/cpython/tree/3.14)。不在访问课程时从 CDN 加载第三方脚本。
