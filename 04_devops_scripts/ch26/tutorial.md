# Ch26 · 定时任务与日志分析：schedule 与 5xx 聚合告警

网关半夜偶发 502，逐条通知会刷屏，五分钟合计又可能掩盖短促的故障。把两个时间尺度分开：**每 5 分钟触发一次检查，按日志里的自然分钟统计 5xx**。这样既能定位哪一分钟出错，又能按严重度决定是否叫醒值班人。

单机脚本可用第三方库 `schedule` 负责触发（依赖组 `--extra devops`），用标准库处理每批数据。先写好能独立运行一次的检查函数，再交给调度器。

![每 5 分钟触发一次检查，但按自然分钟统计 5xx；阈值为 2 时，10:00 的 2 次是警告，10:01 的 4 次是严重告警。](../../web/assets/diagrams/ch26.svg)

## 速查：进程内定时调度

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `schedule.every(5).minutes.do(check)` | 每 5 分钟检查一次，返回 `Job` | 注册到模块的默认任务表；传 `check`，写 `check()` 会立即调用 |
| `schedule.every().day.at("09:00").do(report)` | 每天固定时刻运行 | 默认用本地时间；与每隔 24 小时的意图不同 |
| `schedule.Scheduler()` | 为脚本或测试隔离任务表 | `s = schedule.Scheduler()` 后，注册和轮询都用 `s` |
| `job.interval, job.unit` | 核对注册参数 | 上面的周期任务为 `5, 'minutes'` |
| `schedule.run_pending()` | 检查默认表并执行到期任务 | 需要宿主反复调用；错过三轮不会补跑三次 |
| `job.run()` | 不等到期，主动执行一次 | 返回回调结果，并重新计算下次运行时间 |
| `schedule.cancel_job(job)` | 取消指定任务 | 本地实例上的任务用 `s.cancel_job(job)` |
| `schedule.clear()` | 清空默认任务表 | 会影响同进程其他模块；可用 `job.tag("ops")` 后按 `schedule.clear("ops")` 清理 |

## 经典写法：不等五分钟，验证任务真的会触发

与 Java `ScheduledExecutorService` 不同，`do` 不启动后台线程。下面把首次到期点设到过去，让真正的轮询逻辑执行一次；不等待，也不污染全局任务表。

```python
from datetime import datetime
import schedule

s = schedule.Scheduler()
checks = []
job = s.every(5).minutes.do(checks.append, "网关")
print(job.interval, job.unit, checks)  # 5 minutes []
job.next_run = datetime.min           # 仅用于演示已到期
s.run_pending()
print(checks)                         # ['网关']，没有补跑历史轮次
s.cancel_job(job)
print(len(s.jobs))                    # 0
```

常驻进程可让主循环每秒调用一次 `run_pending()`。默认串行执行，慢任务会挡住其他任务；上例的间隔从回调结束后重新算，不是固定速率。进程一停任务表就丢了。可用 systemd 或 Supervisor 守护进程，或直接让 cron / systemd timer 启动单次检查脚本；需要多机分发与重试时再考虑任务队列。

## 速查：从日志行到告警报告

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `re.compile(pattern)` | 预编译并复用日志规则 | 原始字符串 `r"\s+"` 表示一个或多个空白字符 |
| `rx.search(line)` | 在任意位置找第一处匹配 | 相当于 Java `Matcher.find()`；失败返回 `None`，上游可跳过 |
| `rx.match(line)` | 只从行首开始匹配 | 时间戳前有 `gw ` 时，直接匹配日期会失败 |
| `m.group(1), int(m.group(2))` | 取时间戳与数字状态码 | 捕获组从 1 开始，`group(0)` 是整个匹配；不能只搜三位数字，否则可能取到年份的一部分 |
| `ts[:16]` | 固定宽度时间戳截到分钟 | `2026-07-24T10:00:59` → `2026-07-24T10:00`；跨时区先统一时区 |
| `500 <= status < 600` | 链式比较筛出 5xx | 含 500、599，不含 600 |
| `counts[k] = counts.get(k, 0) + 1` | 流式累加，缺键从零开始 | 类似 Java `map.merge(k, 1, Integer::sum)`；单独 `get` 不会写回 |
| `sorted(k for k, n in counts.items() if n >= t)` | 筛出达到阈值的分钟并排序 | 字典保留插入顺序，不保证时间顺序；同一时区的定宽日期串可直接排序 |
| `"critical" if n >= 2 * t else "warning"` | 为已达标的告警分级 | 正阈值 `t=3` 时，3～5 为警告，6 起为严重 |
| `json.dumps(alert, ensure_ascii=False)` | 将字典序列化为 JSON 文本 | 保留可读中文；推送端不需要反向解析报告 |
| `"\n".join(rows)` | 把标题和各条明细拼成报告 | 对应 Java `String.join`；无告警时单独给出正常文案 |

## 例题：从乱序网关日志生成值班报告

输入如下，同一时区，允许服务名前缀和脏行。每个自然分钟至少 **2** 条 5xx 就告警，达到 **4** 条升级为 `critical`。要求按时间升序列出分钟、次数和级别，忽略 200、600 及无法匹配的行。没有达标分钟时输出 `系统正常：无 5xx 达标告警`。

思路：逐行解析，只保存每分钟的计数。读完再筛选、排序，避免乱序日志让同一分钟被拆成两组。正则只检查字段形状，不校验日期是否存在。

```python
import re

rx = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\s+(\d{3})(?!\S)")

def parse(line):
    m = rx.search(line)
    if m is None:
        return None
    return m.group(1)[:16], int(m.group(2))

def count_errors(lines):
    counts = {}
    for line in lines:
        parsed = parse(line)
        if parsed is None:
            continue
        minute, status = parsed
        if 500 <= status < 600:
            counts[minute] = counts.get(minute, 0) + 1
    return counts

def alert(minute, n, t):
    return {
        "minute": minute, "count": n, "threshold": t,
        "severity": "critical" if n >= 2 * t else "warning",
        "message": f"{minute} 5xx={n} (阈值 {t})",
    }

def inspect_logs(lines, threshold):
    counts = count_errors(lines)
    minutes = sorted(k for k, n in counts.items() if n >= threshold)
    return [alert(k, counts[k], threshold) for k in minutes]

def report(alerts):
    if not alerts:
        return "系统正常：无 5xx 达标告警"
    rows = [f"5xx 告警报告（共 {len(alerts)} 条）"]
    for a in alerts:
        rows.append(f"[{a['severity']}] {a['message']}")
    return "\n".join(rows)

lines = [
    "gw 2026-07-24T10:01:03 503 GET /pay",
    "2026-07-24T10:00:01 500", "bad line",
    "2026-07-24T10:01:20 502", "2026-07-24T10:00:30 200",
    "2026-07-24T10:01:26 599", "2026-07-24T10:00:59 503",
    "2026-07-24T10:01:48 500", "2026-07-24T10:00:56 600",
]
print(report(inspect_logs(lines, 2)))
print(report(inspect_logs(lines, 5)))
```

核对：先出现的 `10:01` 被排到第二行明细。把阈值改成 5 后，最高计数也不够，最后一行来自第二次检查。

```text
5xx 告警报告（共 2 条）
[warning] 2026-07-24T10:00 5xx=2 (阈值 2)
[critical] 2026-07-24T10:01 5xx=4 (阈值 2)
系统正常：无 5xx 达标告警
```

> **Python 思路**：生成器只筛分钟键，列表推导再用 `counts[k]` 取回次数。让处理函数返回字典列表，打印只发生在最外层。这样同一批告警既能生成群消息，也能按 `severity` 分流或入库。

实际接入时，定时回调每次要读取**新数据**，不要反复扫描整份历史日志。按读取位置增量消费时，要把尚未结束的分钟留到下轮合并，否则同一分钟的两条错误分属两批，就会漏报。

## 自测

**选做 Lab：重扫去重，但允许升级。** 在报告前加一道过滤，按 `(minute, severity)` 记录已通知的告警。保持阈值 2，连续两次输入原样例，第三次在原样例追加同日 `10:00:40 502` 和 `10:00:41 503` 两条完整日志。验收：三轮新增告警数分别为 `2、0、1`，最后一条是 `10:00 critical`。如果只用分钟作键，会漏掉哪次通知？

原题均为选练，推荐 `alert_on_spikes`（§26.6）、`format_report`（§26.7）、`schedule_job`（§26.8）。[原作业](./ch26_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
