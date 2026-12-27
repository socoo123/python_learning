# Ch25 · CLI 工具开发：Typer + Rich

值班同事要看热门 IP，流水线要解析同一份统计。若先打印「分析完成」再输出 JSON，人能看懂，管道却读不进去。用 Typer 校验参数，Rich 渲染给人看的报告，给机器的输出则约定好数据格式和退出码。

不同于 Java Picocli 在类和字段上写注解，Typer 像 FastAPI 一样读取函数签名。命令负责输入输出，统计函数只返回数据。示例依赖 `--extra devops`。

## 速查：声明命令与参数

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `app = typer.Typer(help="日志分析")` | 建立 CLI | 在 `if __name__ == "__main__":` 下调用 `app()`，避免导入即执行 |
| `@app.command()` | 把函数注册成命令 | 函数名给出命令名，文档字符串进入 `--help` |
| `@app.callback()` | 固定为命令组，接收全局选项 | 单命令无回调时用 `tool access.json`；加回调或第二个命令后用 `tool analyze access.json` |
| `name: str`、`loud: bool = False` | 按签名推断参数 | 无默认值的 `name` 是必填位置参数；布尔选项用 `--loud` 开启 |
| `path: Path = typer.Argument(..., exists=True, dir_okay=False)` | 接收已有文件的路径 | `...` 表示必填；`Path` 来自 `pathlib`，单写类型不检查存在性 |
| `source: typer.FileText = typer.Argument(...)` | 直接接收打开的文本流 | 传文件名读文件，传 `-` 读标准输入；与拿到 `Path` 不同 |
| `top: int = typer.Option(5, "--top", "-n", min=1, help="IP 数")` | 声明默认值、长短名、范围和帮助 | `--top 3` 等价于 `-n 3`；传 `0` 在进入函数前就会被拒绝 |
| `fmt: str = typer.Option("table", "--format", "-f")` | 选择输出格式 | `-f json` 给机器读；要限制取值可用枚举代替 `str` |

## 速查：统计、渲染与进程接口

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `json.loads(path.read_text(encoding="utf-8"))` | 读取并解析 JSON 日志数组 | 已有文件流用 `json.load(source)`；逐行 JSON 不能当成一个数组读 |
| `dict(Counter(r["status"] for r in logs))` | 统计各状态码次数 | 生成器逐条取值；`dict()` 把计数器转为普通字典 |
| `Counter(r["ip"] for r in logs).most_common(n)` | 取访问次数降序的前 n 个 IP | 返回 `(ip, 次数)` 列表；同频按首次出现顺序，n 过大返回全部 |
| `[r for r in logs if r["status"] >= threshold]` | 保序筛出错误记录 | 阈值 `500` 包含 `500`；生成新列表，不复制其中的字典 |
| `Table(title="Top IP")`、`table.add_column("次数", justify="right")` | 构造表格 | 按显示顺序加列，数字靠右 |
| `table.add_row(*row)` | 把一行拆成多个单元格 | `row = [ip, str(count)]`；不解包会把列表当成单个单元格而报错 |
| `Panel(body, title="摘要", border_style="green")` | 为摘要加标题和边框 | 可装文字或表格；告警不能只靠颜色 |
| `console.print(table)` | 渲染组件 | 构造时不打印；`Console(stderr=True)` 可让进度提示走标准错误 |
| `typer.echo(json.dumps(data, ensure_ascii=False))` | 向标准输出写 JSON | `echo` 处理换行和终端编码；诊断用 `typer.echo(msg, err=True)` |
| `raise typer.Exit(code=1)` | 报告执行失败 | `0` 正常，`1` 本例数据错误，`2` 用法错误。`return 1` 不能设置退出码 |
| `CliRunner().invoke(app, args, input=text)` | 在进程内按真实参数调用 CLI | `args` 不含程序名；分别检查 `result.exit_code`、`result.stdout`、`result.stderr` |

## 经典写法：返回 Rich 组件，把打印留给调用者

`analyze access.json -n 3` 显示 Top IP 和状态分布。`report access.json --threshold 500` 复用统计结果，依次打印状态面板、Top IP 表、错误明细表（IP、路径、状态码）。

```python
from io import StringIO
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

def summary(status):
    body = "\n".join(f"{code}: {n} 次" for code, n in sorted(status.items()))
    return Panel(body, title="状态码摘要")

table = Table(title="Top IP")
table.add_column("IP")
table.add_column("次数", justify="right")
for ip, count in [("10.0.0.8", 2), ("10.0.0.3", 1)]:
    table.add_row(ip, str(count))

out = StringIO()
console = Console(file=out, width=32, force_terminal=False, color_system=None)
console.print(summary({500: 1, 200: 2}))
console.print(table)
print(out.getvalue(), end="")
```

`StringIO` 接收渲染文本，无需替换全局 `System.out`。检查 `200: 2 次` 在 `500: 1 次` 前，不锁死边框、空格或 ANSI 色码。

## 例题：让流水线分清坏日志和参数错误

输入 JSON 数组，每条记录有字符串 `ip` 和整数 `status`。用 `-n 1` 只取访问最多的 IP，但状态码仍统计全部。下例应得到 `{"status":{"200":2,"500":1},"top_ips":[["10.0.0.8",2]]}`。JSON 语法错只写标准错误，退出 `1`；`-n 0` 退出 `2`。

先让 Typer 校验选项，再解析数据。测试以 `-` 和 `input=` 传入文本，不落盘。单命令折叠后无需传 `analyze`。

![参数错误、坏 JSON 和成功输出发生在不同阶段，分别返回退出码 2、1 和 0。](../../web/assets/diagrams/ch25.svg)

```python
import json
from collections import Counter
import typer
from typer.testing import CliRunner

app = typer.Typer()

def stats(logs, n):
    status = Counter(r["status"] for r in logs)
    ips = Counter(r["ip"] for r in logs)
    return {"status": dict(status), "top_ips": ips.most_common(n)}

@app.command()
def analyze(
    source: typer.FileText = typer.Argument(..., help="日志文件，- 表示标准输入"),
    top: int = typer.Option(5, "--top", "-n", min=1),
):
    """统计状态码与热门 IP。"""
    try:
        logs = json.load(source)
    except json.JSONDecodeError:
        typer.echo("日志不是合法 JSON", err=True)
        raise typer.Exit(code=1)
    typer.echo(json.dumps(stats(logs, top)))

text = """[{"ip":"10.0.0.8","status":200},
           {"ip":"10.0.0.3","status":500},
           {"ip":"10.0.0.8","status":200}]"""
runner = CliRunner()
ok = runner.invoke(app, ["-", "-n", "1"], input=text)
bad = runner.invoke(app, ["-"], input="[")
usage = runner.invoke(app, ["-", "-n", "0"], input=text)
assert (ok.exit_code, bad.exit_code, usage.exit_code) == (0, 1, 2)
assert bad.stdout == "" and bad.stderr.strip() == "日志不是合法 JSON"
payload = json.loads(ok.stdout)
assert payload == {"status": {"200": 2, "500": 1}, "top_ips": [["10.0.0.8", 2]]}
print(ok.exit_code, payload)
print(bad.exit_code, bad.stderr.strip())
print(usage.exit_code, bool(usage.stderr))
```

后两行应为 `1 日志不是合法 JSON`、`2 True`。只捕获 `JSONDecodeError`，避免把字段缺失误报成 JSON 语法错误。

> **Python 思路**：直接解析 `ok.stdout`，多一行欢迎语都会使测试失败。纯函数里状态码键是整数，排名项是元组；JSON 往返后键变字符串，元组变列表。断言读回的数据，不比较文本排版。

## 自测

**选做**：给例题增加 `--threshold`，默认 `500`，先筛选再做两项统计。同一输入传 `--threshold 500` 应只剩 `{"status":{"500":1},"top_ips":[["10.0.0.3",1]]}`；改为 `503` 应得到 `{"status":{},"top_ips":[]}`，两次都退出 `0`。

[原作业](./ch25_assignment.py)（均为选练）：推荐 `make_table`（§25.4）、`analyze`（§25.6）、`report`（§25.7）。[展开原讲义](./full.md) · [复习卡](./review.md)
