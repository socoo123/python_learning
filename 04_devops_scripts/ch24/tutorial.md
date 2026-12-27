# Ch24 · 进程与子进程管理：subprocess / psutil 与容量监控

夜间巡检时，探测命令退出码是 3，日志盘只剩 12 GiB。如何让探测失败不耽误容量告警？用标准库 `subprocess` 调工具，用 `psutil`（项目 `--extra devops`）跨平台读本机指标，再把快照交给独立的告警规则。

## 速查：启动命令、读输出、收进程（§24.1–24.3、24.8）

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `subprocess.run(args)` | 等待并返回 `CompletedProcess` | `r.args` 为原参数；`r.returncode` 通常 0 成功，POSIX 下 `-N` 表示信号 N 终止 |
| `subprocess.run([exe, arg], shell=False)` | 避免 shell 解释分号等字符 | 不拼输入给 `shell=True`；仍要防工具把参数误当选项 |
| `capture_output=True` | 捕获 `r.stdout` 和 `r.stderr` 到内存 | 默认继承父进程的流，两字段为 `None` |
| `text=True` | 捕获 `str` 而非 `bytes` | 旧名 `universal_newlines=True`；可指定 `encoding="utf-8"` |
| `timeout=5` | 限制等待秒数，默认不限 | `run` 超时杀掉并回收直接子进程，再抛 `subprocess.TimeoutExpired` |
| `check=True` | 非零退出抛 `subprocess.CalledProcessError` | 默认不抛，也可事后调 `r.check_returncode()` |
| `subprocess.Popen(args, stdout=subprocess.PIPE, text=True)` | 不等退出，逐行读 `p.stdout` | 最后 `p.wait()` 取退出码；另一路管道只接不读可能阻塞 |
| `p.communicate(timeout=5)` | 排空管道并等待，返回 `(out, err)` | 超时不会自动杀进程，可 `p.kill()` 后再 `p.communicate()` |
| `subprocess.Popen(args, stdin=p1.stdout)` | 串联管道 | 下游启动后父进程调 `p1.stdout.close()`，使上游能收到断管信号；两端都要回收 |
| `start_new_session=True` | POSIX 子进程另起会话 | 长驻服务仍需管理日志和重启 |
| `p.terminate()` / `p.kill()` | POSIX 发 SIGTERM / SIGKILL | Windows 均强制终止；脚本可用 `signal.signal(signal.SIGTERM, handler)` 注册清理逻辑 |

## 经典写法：区分启动失败、超时和非零退出

`run` 合并了 Java 的 `ProcessBuilder.start()`、读流和 `waitFor()`。用当前解释器作离线探针：

![启动失败没有子进程退出码；进程已经启动时，还要区分超时、非零退出和成功。](../../web/assets/diagrams/ch24.svg)

```python
import subprocess
import sys


def probe(args: list[str], timeout: float = 5) -> tuple[bool, str]:
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return False, f"命令不存在: {args[0]}"
    except PermissionError:
        return False, f"无执行权限: {args[0]}"
    except subprocess.TimeoutExpired:
        return False, "命令超时"
    if r.returncode == 0:
        return True, r.stdout.strip()
    detail = (r.stdout + r.stderr).strip()
    return False, f"退出码 {r.returncode}: {detail}"


print(probe([sys.executable, "-c", "print('ready')"]))
bad = "import sys; print('busy', file=sys.stderr); sys.exit(3)"
print(probe([sys.executable, "-c", bad]))
print(probe([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.1))
```

依次得到 `(True, 'ready')`、`(False, '退出码 3: busy')`、`(False, '命令超时')`。

> **Python 思路**：EAFP 是直接运行，把预期异常转成单次探测结果。先查文件是否存在也挡不住它随后被删；裸 `except:` 会吞掉人为中断。

## 速查：跨平台 ping（§24.4）

按 `platform.system()` 选参数。下表只展示向回环地址发一个包、等 2 秒的命令。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `ping -n 1 -w 2000 127.0.0.1` | `Windows` 指定次数和等待时间 | 小写 `-w`，毫秒 |
| `ping -c 1 -W 2000 127.0.0.1` | `Darwin`（macOS）等回复 | 大写 `-W`，毫秒 |
| `ping -c 1 -W 2 127.0.0.1` | `Linux`（iputils）等回复 | 同样是 `-W`，单位却是秒 |

外层再用 `run(args, timeout=4)` 兜底。作业用 `returncode == 0` 判通，缺工具或超时记 `False`；生产中要区分缺工具、禁用 ICMP 与服务故障。`.invalid` 仍可能触发解析，离线用固定结果。

## 速查：psutil 采样与容量单位（§24.5）

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `psutil.virtual_memory()` | 系统内存快照 | `.total`、`.available`、`.used` 为字节；`.percent` 按可用量计算，已是 0–100 |
| `psutil.disk_usage(path)` | 查路径所在分区，非目录大小 | `.total`、`.used`、`.free` 为字节，`.percent` 为使用率 |
| `n / 1024**3` | 字节转 GiB | `1073741824` → `1.0`；作业 `disk_free_gb` 用 GiB，十进制 GB 才除以 `1000**3` |
| `psutil.cpu_percent(interval=0.1)` | 阻塞采样 CPU 使用率 | 无间隔时算距上次调用的均值，首值要丢弃 |
| `psutil.process_iter(["pid", "name", "memory_info"])` | 遍历进程 | `p.info["memory_info"].rss` 为驻留字节数，注意权限 |
| `psutil.net_io_counters()` | 查累计收发字节 | `.bytes_sent`、`.bytes_recv` 两次差值除以间隔秒数得速率 |

## 经典写法：每次巡检只采一份快照

`psutil` 用命名元组统一了 Java 里分散在 MXBean 和文件系统接口的指标。实机采样只核对范围：

```python
import psutil

vm = psutil.virtual_memory()
disk = psutil.disk_usage(".")
metrics = {"memory_percent": vm.percent, "disk_free_gb": disk.free / 1024**3}
print("内存比例有效:", 0 <= metrics["memory_percent"] <= 100)
print("剩余容量有效:", 0 <= metrics["disk_free_gb"] <= disk.total / 1024**3)
```

## 例题：重放一次磁盘告警（§24.6–24.7）

两台主机一通一断，本机内存 80% 恰抵上限，磁盘剩 12 GiB 低于下限 20 GiB，缺 CPU 采样。汇总连通性、指标和告警：**等于不报，缺值跳过，按配置顺序输出**。预期可达 `1/2`，仅报 `disk_free_gb=12.0 低于下限 20.0`。

让纯函数只读字典，`rpartition("_")` 只拆最后一个下划线，保留完整指标名。

```python
def alerts(metrics, limits):
    messages = []
    for key, limit in limits.items():
        name, _, bound = key.rpartition("_")
        value = metrics.get(name)
        if value is None:
            continue
        if bound == "max" and value > limit:
            messages.append(f"{name}={value} 超过上限 {limit}")
        elif bound == "min" and value < limit:
            messages.append(f"{name}={value} 低于下限 {limit}")
    return messages


def report(hosts, metrics, limits=None):
    return {
        "hosts": hosts, "up_count": sum(hosts.values()), "total": len(hosts),
        **metrics, "alerts": alerts(metrics, limits) if limits else [],
    }


hosts = {"web-01": True, "web-02": False}
metrics = {"memory_percent": 80.0, "disk_free_gb": 12.0}
limits = {"memory_percent_max": 80.0, "disk_free_gb_min": 20.0, "cpu_percent_max": 90.0}
result = report(hosts, metrics, limits)
print(f"可达 {result['up_count']}/{result['total']}", result["alerts"])
print("未配置阈值:", report({}, metrics)["alerts"])
```

实机用 `{h: ping_host(h) for h in hosts}` 构造状态表，`sum` 把 `True` 当 1。空表计数 `0/0`，无阈值返回 `[]`。必采项缺失应另报采集失败。

## 自测

**选做**：把例题的内存改成 `87.5`、磁盘改成 `0.0`，再把磁盘规则移到配置首位。应依次出现 `disk_free_gb=0.0 低于下限 20.0`、`memory_percent=87.5 超过上限 80.0`。若只报一条，检查是否把零误当作缺值。

原题均为选练，推荐 `run_command_safely`、`check_thresholds`、`health_report`。 [原作业](./ch24_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
