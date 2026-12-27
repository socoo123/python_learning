# Python 工程手册

给有 Java 后端经验、需要用 Python 做 Web 和 AI 工程的人。五个模块、33 章。**压缩讲解，不缩知识面。** 先用表格判断选什么，再用一段代码核对自己对行为的理解。

[教材目录](SYLLABUS.md) · [浏览器手册](web/index.html) · [函数速查](web/modules/reference.html) · [实战 Lab](web/modules/labs.html)

## 想试一段代码

Mac 双击 `web/启动学习站.command`，或在仓库根目录运行：

```bash
python3 -m http.server 5188 --bind 127.0.0.1 --directory web
```

打开 <http://127.0.0.1:5188>。精简版的纯 Python 示例可以修改、运行、停止、还原；涉及 Web 服务、系统能力或第三方依赖的示例看本机实测输出。双击 `web/index.html` 也能离线阅读和搜索，直接打开文件时只显示实测结果。

## 按需要读，不靠清题库推进

- **想查一个写法**：在速查页搜 `groupby`、`分组` 或 `超时`，比较作用和边界，点写法跳回对应表格行。
- **想补一块知识**：进章节 `tutorial.md`，先读概念、速查和经典写法，再看一道完整例题。原来的逐节推导、Java 对照和坑点保存在同目录 `full.md`，章节页也有直达原文的小节索引。
- **想知道自己是否看懂**：改一个输入，先预判输出。自测、原作业与[复习卡](REVIEW.md)均为选用。个人 `.py` 作业不被构建或实验命令覆盖。

## 想交付一个工程改动

准备 Python 3.11+ 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。四个项目任选一个，不要求按顺序做；首次运行会安装依赖，验收本身无需模型密钥。

| 项目 | 你要解决的故障 | 项目标识 |
|---|---|---|
| [物流回调](labs/projects/shipping/brief.md) | 迟到的旧消息把已签收状态覆盖了 | `shipping` |
| [考试服务](labs/projects/exam/brief.md) | 两个老师同时批改，或成绩提前暴露 | `exam` |
| [带证据的知识库](labs/projects/evidence/brief.md) | 找错版本、串租户、引用并不存在的证据 | `evidence` |
| [有审批的 Agent](labs/projects/approval/brief.md) | 批准的动作被改写，重启后重复执行 | `approval` |

```bash
uv run python -m labs.workshop start shipping
uv run python -m labs.workshop check shipping
```

`start` 创建个人文件 `labs/work/shipping.py`，不会覆盖已有实现。`check` 第一次有失败是要你接手的需求。修好后再用 `uv run python -m labs.workshop reference shipping` 比较参考版。**`labs/work/` 默认不纳入 Git；需要长期保存时请另行备份。**

想先读现有服务再动手，用 `uv run python -m labs.demo`，再看[订单导读](labs/ch01.md)。默认用离线规则，不假装在调用模型。`uv run pytest` 验收参考项目和基础设施；个人版用 `check`，原章节作业按路径单独运行。
