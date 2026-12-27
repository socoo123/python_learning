# Ch27 · 配置管理与系统监控：psutil 巡检、端口探活与 Webhook 告警

几台订单机需要每 5 分钟检查一次磁盘和数据库端口，用 Python 脚本定时采样即可。若数据库拒连，告警机器人又返回 503，就有两件事要追查：**服务是否健康**和**通知是否送达**。

![数据库拒连会让巡检报告判为异常；Webhook 返回 503 则表示通知失败，下次故障仍可重试。](../../web/assets/diagrams/ch27.svg)

## 速查：配置与 psutil 采集

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `os.environ.get("WEBHOOK_URL")` | 从环境取机器人地址 | 缺失返回 `None`；URL 常含令牌，不进代码和日志 |
| `float(env.get("DISK_THRESHOLD", 80))` | 环境覆盖默认值并转数字 | `"100" < "80"` 按字典序为真；空串不是缺省值，会抛 `ValueError` |
| `pydantic_settings.BaseSettings` | 继承后自动读环境并在启动时校验 | `disk_threshold: float = 80` 有默认；`webhook_url: str` 必填 |
| `du = psutil.disk_usage(path)` | 查路径所在分区的使用率 | `du.percent` 已是百分数；日志独立挂载时查日志目录而非 `/` |
| `round(du.free / 1024**3, 2)` | 剩余字节转 GiB | `du.total` 同理；作业字段名为 `free_gb`、`total_gb` |
| `psutil.virtual_memory().percent` | 读系统内存使用率 | `81.5` 表示 81.5%，不是某个进程的占用 |
| `psutil.cpu_percent(interval=0.1)` | 阻塞采样 0.1 秒的 CPU 使用率 | 不传间隔时按上次调用算差值，首次结果无意义，应丢弃 |
| `percent < threshold` | 统一水位健康判据 | `80 < 80` 为 `False`；用原始值判断，显示时再舍入 |

## 速查：TCP、报告与 Webhook

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `with socket.create_connection((host, port), timeout=2.0):` | 尝试 TCP 握手，退出自动关闭 | 超时单位为秒，不是含 DNS 的总时限；连上 5432 不代表 SQL 能执行 |
| `except OSError:` | 捕获拒连、超时、DNS 失败 | 记录 `host`、`port`、`ok=False`，继续探活 |
| `c.get("ok", False)` | 缺键按失败处理 | `ok` 应为布尔值，字符串 `"False"` 反而为真 |
| `all(c.get("ok", False) for c in checks.values())` | 如 Java `allMatch`，一项失败即短路 | `all([])` 为 `True`；生产若要求必检项齐全，另查缺项 |
| `json.dumps(payload).encode("utf-8")` | 字典转 JSON 文本再转请求字节 | `ensure_ascii=False` 可保留可读中文 |
| `urllib.request.Request(url, data=body, headers=headers, method="POST")` | 构造请求，不发送 | 显式设 `Content-Type: application/json`，按飞书、钉钉或 Slack 的格式包装报告 |
| `with urllib.request.urlopen(req, timeout=5) as resp:` | 真正发请求并释放响应 | 标准库无需额外 HTTP 包；复杂鉴权、连接池可选 HTTPX 或 Requests |
| `200 <= resp.status < 300` | 判断 HTTP 层是否成功 | `204` 成功；`urlopen` 遇 503 通常抛 `HTTPError`，部分平台还须检查响应体业务码 |
| `monkeypatch.setattr(module, "check_disk", fake)` | 在调用方模块替换采集函数 | 同样替换发送函数，离线核对传入阈值、报告和推送次数 |

## 经典写法：按默认表读配置，再汇总快照

不必像 Spring 那样配置注入容器。入口传 `os.environ`，测试传普通字典，只读默认表里声明的键。

```python
def inspect_snapshot(env, sample):
    defaults = {"disk": 80, "memory": 80, "cpu": 90}
    limits = {k: float(env.get(f"{k.upper()}_THRESHOLD", v))
              for k, v in defaults.items()}
    checks = {k: {"percent": sample[k], "ok": sample[k] < limit}
              for k, limit in limits.items()}
    return {"overall_ok": all(c.get("ok", False) for c in checks.values()),
            "checks": checks}

report = inspect_snapshot({"DISK_THRESHOLD": "95"},
                          {"disk": 91, "memory": 80, "cpu": 42})
print(report["overall_ok"], [k for k, c in report["checks"].items() if not c["ok"]])
# False ['memory']
```

> **Python 思路**：先把每项检查做完并存进字典，再用生成器喂给 `all()`。如果把真实探活放进 `all()`，第一个失败就会让后续目标根本没被检查。

作业 `run_inspection` 只查三项水位。部署时把 `WATCH_PORTS=db:5432,redis:6379` 按逗号拆项，用 `host, port = item.rsplit(":", 1)`、`int(port)` 解析，探活结果并入 `checks` 再汇总。

## 经典写法：离线检查 Webhook 请求

```python
import json
from urllib.request import Request

payload = {"text": "订单机内存达到 80%"}
body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
req = Request("https://alerts.invalid/hook", data=body, method="POST",
              headers={"Content-Type": "application/json"})
print(req.get_method(), req.get_header("Content-type"), req.data.decode())
# POST application/json {"text": "订单机内存达到 80%"}
```

这里只构造请求。线上按 EAFP 直接尝试：只在通知边界用 `try` 包住序列化、构造和发送，`except Exception` 记脱敏错误并返回 `False`，避免裸 `except:` 吞掉退出信号。报告另存；`webhook_sent` 的 `None`、`False`、`True` 依次表示未发、失败、成功。

## 例题：同一故障只在送达后静默

**输入**：离线回放下列九条 `(目标, ok)` 和四次 HTTP 回执，不联网。**要求**：各目标独立计数，连败两次才告警。未送达则下次失败重试，成功后静默到恢复。预期 `[None, None, False, True, True, None, None, None, True]`。

**解法**：字典计数，集合记已通知的故障。只有决定发送时才消费一条回执。

```python
def replay(events, statuses):
    replies = iter(statuses)
    streak, muted = {}, set()
    for key, ok in events:
        sent = None
        if ok:
            streak.pop(key, None)
            muted.discard(key)
        else:
            streak[key] = streak.get(key, 0) + 1
            if streak[key] >= 2 and key not in muted:
                sent = 200 <= next(replies) < 300
                if sent:
                    muted.add(key)
        yield sent

disk, db = ("disk", False), ("db:5432", False)
events = [disk, db, disk, db, disk, disk, ("disk", True), disk, disk]
print(list(replay(events, [503, 204, 200, 200])))
```

第 3 条磁盘通知失败，第 4 条 DB 独立送达，第 5 条磁盘重试成功，第 6 条才被抑制。连续两次确认会多等一个采样周期，磁盘即将写满等紧急情况可直接通知。

用 `schedule.every(5).minutes.do(job)` 注册，循环 `schedule.run_pending()` 后短暂休眠，交给 systemd 或 Supervisor 守护。cron 每次启动新进程，须按主机和检查项持久化计数与静默状态。每轮记录水位和回执，连续投递失败改走短信或电话。

## 自测

**选做**：把连续失败门槛改成 3。输入 `events = [db, db, disk, db, db, db]`，回执 `[503, 204]`，应输出 `[None, None, None, False, True, None]`。为什么条件不能写成 `== 3`？

原题均为选练，推荐 `check_port`、`send_webhook`、`run_inspection`。示例仅用标准库，实机采集与定时使用 `--extra devops`。

[原作业](./ch27_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
