# 线上考试：交卷重试、双人抢批与统一放榜

收卷铃响前，考生提交后断网；两位老师随后打开同一份答卷，后一次保存覆盖了第一次。教务处还发现，一个缺考的人会让整场考试无法放榜。你要改造现有 FastAPI 服务，让交卷可确认、批改只生效一次、全场成绩同时可见，并在换进程后仍能说明谁给了多少分。

![以一份已交答卷为例：先保存的成绩生效，第二次提交不能覆盖第一次批改。](../../../web/assets/diagrams/lab-exam.svg)

## 从旧流程接手

先修：Ch15 请求校验、Ch16 依赖注入、Ch19 数据库事务、Ch20 接口测试。本题用标准库 `sqlite3`，不需要 ORM、账号系统或出题后台。以下命令均在仓库根目录运行。

```bash
uv run python -m labs.workshop start exam
uv run python -m labs.workshop check exam
uv run python -m labs.workshop reference exam
```

`start` 仅首次复制，之后只改 `labs/work/exam.py`。起点已经可以让两名考生都交卷、老师改稿、管理员放榜，预期通过 7/13 项。旧规则是统一收卷时间、拒绝一切重交、发布前可反复改分、全员交齐才放榜。先读失败的 HTTP 断言，再改四个写接口。`labs/projects/exam/scenario.py` 提供快照、校验、角色和连接，`queries.py` 提供只读接口，`test_acceptance.py` 是两版共用的黑盒验收。

## 目标契约

一份数据库文件只承载一场历史考试。2026-09-01 北京时间 **[09:00, 10:00)** 开放，个人时长 30 分钟，不超过全场截止。所有时刻用带时区的 ISO 8601 表示，服务端按 UTC 比较。只收完整提交，不保存草稿；超时未交按缺考，不代造答卷。全场时段 `phase` 与放榜标志 `results_published` 是两个维度：`open` 不代表能查分，`closed` 也不代表已经放榜。

除公开状态外，用 `X-Actor` 选择本地演示身份：考生 `s1`、`s2`，老师 `t1`、`t2`，管理员 `admin`。这个头可随意伪造，不是生产认证；仅在回环地址运行。成功为 200；身份缺失或未知 401，角色不符或越权 403，请求体无效 422，状态冲突 409。

| 接口 | 谁调用 | 成功结果与边界 |
|---|---|---|
| `GET /exam` | 公开 | `opens_at`、`closes_at`、`phase`（`scheduled` → `open` → `closed`）、`results_published` |
| `POST /start` | 考生 | `paper` 与个人 `deadline`；重复进入不续时；已交卷或到点拒绝 |
| `POST /submit` | 考生 | 先开考；只返回首次 `submitted_at`。同答案重试即使跨过截止仍取原回执，换答案拒绝 |
| `GET /pending` | 老师 | 仅全场结束后、放榜前；按学号列出待批的 `student`、`essay` |
| `POST /grade/{student}` | 老师 | 对一份待批卷给 `points` 和 `feedback`，返回学号、`teacher` 与分数。首个成功后任何人再批都冲突 |
| `POST /publish` | 管理员 | 全场结束且至少一人交卷，所有已交卷均批完才设 `results_published=true`，不能重复发布 |
| `GET /results/{student}` | 本人 | 放榜前 409，放榜后缺考 404；返回学号、`automatic`、`points`、`total`、老师及批注 |

试卷固定：单选 B 得 20 分；多选 A、C 全对得 30 分，漏选、多选都不得分，顺序无关，重复选项非法。问答 `essay` 为 1–2000 字符，人工分为 0–50 的整数，`feedback` 为 1–500 字符；文本去首尾空白。身份与分数不由交卷请求指定。

## 动手顺序

1. **限时**：找出首次开考的持久化证据。分别推演 09:05、09:55 开考，在截止前一微秒和截止点交卷。刷新页面、重建应用都不能多给时间。
2. **交卷**：区分第一次写入、同一意图重放和换卷。说明为什么校验截止与寻找原回执的顺序会影响断网考生。答案、选择题分数与回执必须对应同一次写入。
3. **抢批**：待批列表只是一个历史视图。让两名老师拿着同一视图保存，要求一份完整批注获胜，另一方明确收到冲突。零分也是已批。
4. **发布**：明确统计分母，区分未开考、已开考未交、交卷未批和已批。检查与放榜之间不得插入破坏条件的写操作。保留原有查分隔离。

## 本地联调：换进程，不换库

终端 A（Bash 或 Zsh）启动学员版。换参考版时把 `module` 改成 `labs.projects.exam.reference` 并重新执行这一段，使用新库。

```bash
export EXAM_DB="$(mktemp -d)/exam.sqlite3"
module=labs.work.exam
serve_exam() {
  EXAM_NOW="2026-09-01T${1}+08:00" uv run uvicorn "${module}:create_app" --factory --host 127.0.0.1 --port 8091
}
serve_exam 09:05:00
```

终端 B 交两份卷。目标版个人截止是北京时间 09:35，交卷只回时间。也可打开 `http://127.0.0.1:8091/docs` 逐项请求。

```bash
api() {
  curl -sS -w '\nHTTP %{http_code}\n' -H "X-Actor: $1" -H 'Content-Type: application/json' "http://127.0.0.1:8091$2" "${@:3}"
}
answer='{"single":"B","multi":["C","A"],"essay":"统一尺度减少了跨郡核算的误差。"}'
for s in s1 s2; do
  api "$s" /start -X POST
  api "$s" /submit -d "$answer"
done
api s1 /results/s1
```

最后一次应为 409。在终端 A 按 Ctrl+C，只运行 `serve_exam 10:00:00`。终端 B 继续：

```bash
api s1 /submit -d "$answer"
api t1 /pending
api t1 /grade/s1 -d '{"points":38,"feedback":"说明了机制，可再举例。"}'
api admin /publish -X POST
api t2 /grade/s2 -d '{"points":0,"feedback":"请补充论证。"}'
api admin /publish -X POST
api s1 /results/s1
api s2 /results/s1
```

目标版重试取回 09:05 的原回执；两次发布依次为 409、200；`s1` 总分 88，`s2` 冒查返回 403。默认时钟读系统时间；验收通过 `create_app(db_path=数据库文件路径, clock=无参函数)` 注入带时区的 `datetime`，不用等待或修改系统时钟。

## 故障注入与复盘

- 重开一轮，在首次批改前，用两个终端分别以 `t1`、`t2` 对 `s1` 给不同分数及批注。验收还会让两个独立应用共享一个库，用线程屏障同时发请求，不规定谁赢。观察为什么只在单个应用里加锁不够。
- 放榜前后各重启一次。对比原回执、待批列表、最终分数及批注，检查有没有一半来自败方。SQLite 的写事务会串行化写者；考虑哪些计算可以移到事务外，哪些判断必须在事务内重新做。
- 请 AI 审查你的修改：“列出两名老师和一名管理员交错执行时，可能破坏业务约束的最短操作序列；只指出缺失证据，不给补丁。”拿一条序列补行为测试。加难：允许复核老师更正成绩，但要求保留原批注、修改原因及版本，旧页面不得覆盖新决定。
