# Ch06 · 异常与异常链、with 上下文管理器、文件 IO

夜间批处理读到一行残缺的访问日志，可以记下行号继续；如果打不开日志，或汇总入库时断连，就不能报成功。区别在于：**谁能从这次失败中恢复？** 用 `except` 在那一层处理，用 `with` 保证退出时关闭文件、结束计时或回滚事务。

## 速查：异常、控制流与异常链（§6.1、§6.2、§6.4）

Python 没有 Java 的受检异常，不用声明 `throws`。`BaseException` 是根类；业务异常继承 `Exception`，与 `KeyboardInterrupt`、`SystemExit` 分属不同分支。裸 `except:` 连中断和退出也会拦住。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `class BadLine(Exception): pass` | 给调用方一个能单独捕获的业务错误 | 不必写构造器，`str(BadLine("缺字段"))` → `"缺字段"` |
| `ValueError`、`TypeError` | 区分值不合法与操作类型不对 | `int("x")` 抛前者，`"a" + 1` 抛后者 |
| `KeyError`、`IndexError` | 区分缺键与序列越界 | `{}["status"]`、`[][0]`，都不会返回 `None` |
| `ZeroDivisionError` | 识别分母为零 | 空批次算成功率前先定义总数为零时的规则 |
| `try:` / `except (IndexError, ValueError) as e:` | 多种解析错误共用处理逻辑 | 只包可能失败的操作；多个 `except` 从具体到一般，首个匹配即止 |
| `except FileNotFoundError:` | 单独处理文件缺失 | 放在 `except OSError:` 前；权限不足不是文件不存在 |
| `else:` | 只在 `try` 正常走到底时执行 | 提前 `return`、`break`、`continue` 都跳过；这里的异常不由同组 `except` 捕获 |
| `finally:` | 离开前清理，无论成功、异常还是提前返回 | 别在这里 `return`，会盖掉原返回值或异常 |
| `raise BadLine("缺状态码") from e` | 转译异常，显式保留根因 | 等价于给 Java 异常传 cause；新异常的 `__cause__` 指向 `e`，省略 `from` 时通常只有隐式 `__context__` |
| `raise` | 处理后原样重抛当前异常 | 在 `except` 中回滚后使用，外层仍能感知失败 |

> **Python 思路**：EAFP 是直接取字段、转整数，捕获预期失败；LBYL 是事先检查。别先用 `exists()` 再假定打开一定成功，两步之间文件可能消失。但 `int()` 不懂 HTTP，状态码范围仍要自己校验。

## 速查：路径、文件与资源边界（§6.3、§6.5–6.7）

以下 `Path` 来自 `pathlib`。文本 IO 显式指定 UTF-8，不依赖系统默认编码。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `p = Path("logs") / "api.log"` | 跨平台拼路径，替代手拼分隔符 | `p.parent` 是目录，`p.name` 为 `"api.log"`，`p.suffix` 为 `".log"` |
| `p.exists()`、`p.parent.glob("*.log")` | 查路径、枚举匹配项 | 前者返回布尔值；后者惰性产出路径，要稳定顺序用 `sorted()` |
| `p.read_text(encoding="utf-8").splitlines()` | 小文件一次读完并按行拆分 | 自动关闭，返回不带行尾符的列表；大文件别整份加载 |
| `p.write_text(text, encoding="utf-8")` | 一次覆盖写出小报告 | 自动关闭，返回写入字符数；`"\n".join(lines) + "\n"` 补末尾换行 |
| `with p.open(encoding="utf-8") as f:` | 流式读文件，退出自动关闭 | 等价于 `with open(p, "r", encoding="utf-8") as f:` |
| `for n, line in enumerate(f, 1):` | 逐行读取并从 1 编号 | `line.rstrip("\n")` 去行尾换行，保留有意义的空格 |
| `with p.open("w", encoding="utf-8") as f:` | 分段写入报告 | `"w"` 打开即截断，`"a"` 追加；`f.write(text)` 不自动换行 |
| `with manager as x:` / `__enter__(self)` | 进入上下文，返回值绑定给 `x` | 可以返回自身或别的对象；进入失败不会调用该管理器的退出方法 |
| `__exit__(self, exc_type, exc, tb)` | 退出时接收异常类型、实例、回溯 | 正常退出三者均为 `None`；有异常时返回真值会抑制异常，`False` 或 `None` 让它传播 |
| `@contextmanager` / `yield resource` | 用生成器封装一次进入和退出 | 从 `contextlib` 导入；恰好 `yield` 一次，每次 `with` 重新调用工厂函数 |

## 经典写法：退出时计时，失败时回滚

### 类版：退出后还要读取状态

Java 的 `AutoCloseable` 提供 `close()`；Python 把进入和退出分开。计时器返回自身，外层捕获到错误时就能读到耗时。用单调的 `perf_counter()` 测间隔，不用系统日期时间相减。

```python
from time import perf_counter

class Timer:
    def __enter__(self):
        self.start = perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.elapsed = perf_counter() - self.start
        return False

try:
    with Timer() as t:
        int("坏数据")
except ValueError:
    print("解析失败，已记录耗时：", t.elapsed >= 0)  # True
```

### 生成器版：把提交与回滚写在一起

`yield` 前准备资源，产出的值交给 `as`。块正常结束才往下执行；块抛错时，异常会在 `yield` 处重新抛出。若捕获后不再 `raise`，外层会误以为成功。

![两次调用 batch(saved)，第一批提交 11，第二批因 RuntimeError 回滚并重抛；两次退出都清空 rows，saved 只保留 11。](../../web/assets/diagrams/ch06.svg)

用列表演示批次隔离：只有提交才改已入库的数据，回滚只需丢弃暂存内容。真正的数据库要调用驱动的 `commit()` 和 `rollback()`。

```python
from contextlib import contextmanager

@contextmanager
def batch(committed):
    pending = []
    try:
        yield pending
    except Exception:
        print("回滚条数：", len(pending))
        raise
    else:
        committed.extend(pending)
    finally:
        pending.clear()

saved = []
with batch(saved) as rows:
    rows.append(11)
try:
    with batch(saved) as rows:
        rows.append(12)
        raise RuntimeError("连接断开")
except RuntimeError as e:
    print(str(e), saved, rows)  # 连接断开 [11] []
```

## 例题：坏行之后的请求也要计入报告

**输入与要求**：下面四行简化访问日志中，引号内为方法、路径、协议，紧随其后的是状态码。忽略 `/health`，按状态码百位统计其他请求。缺字段或状态码转整数失败时，记录行号和原始异常类型，继续读；文件 IO 错误直接上抛。

**预期**：坏行为 `[(2, 'ValueError')]`，报告依次为 `total: 2`、`2xx: 1`、`5xx: 1`，每项一行。把 `try` 放进循环，才不会在第二行结束整批。这里用自动清理的临时目录实际写出并读回报告。

```python
from pathlib import Path
from tempfile import TemporaryDirectory

class BadLine(Exception):
    pass

def parse(line):
    try:
        _, request, tail = line.split('"', 2)
        _, path, _ = request.split()
        return path, int(tail.split()[0])
    except (ValueError, IndexError) as e:
        raise BadLine("请求或状态码损坏") from e

data = ('"GET /cart HTTP/1.1" 200 8\n'
        'broken\n'
        '"GET /health HTTP/1.1" 200 0\n'
        '"POST /pay HTTP/1.1" 503 0\n')
with TemporaryDirectory() as tmp:
    src, dst = Path(tmp) / "access.log", Path(tmp) / "report.txt"
    src.write_text(data, encoding="utf-8")
    counts, skipped = {}, []
    with src.open(encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            try:
                path, status = parse(line)
            except BadLine as e:
                skipped.append((n, type(e.__cause__).__name__))
            else:
                if path != "/health":
                    bucket = f"{status // 100}xx"
                    counts[bucket] = counts.get(bucket, 0) + 1
    with dst.open("w", encoding="utf-8") as out:
        out.write(f"total: {sum(counts.values())}\n")
        for bucket, count in counts.items():
            out.write(f"{bucket}: {count}\n")
    print(skipped)
    print(dst.read_text(encoding="utf-8"), end="")
```

逐行读省掉了整份日志的内存，但 `skipped` 仍随坏行数增长。若上游已返回字典却缺 `entry["status"]`，那是接口约定被破坏，应把 `KeyError` 串进业务异常并中止聚合，不要当普通脏行跳过。

## 自测

**选做**：在 `parse` 的 `try` 中要求状态码介于 100 和 599，否则抛 `ValueError`。给原样本追加第五行 `"GET /x HTTP/1.1" 600 0`，再追加第六行 `"GET /y HTTP/1.1" 404 1`。验收：坏行号为 `[2, 5]`，报告总数为 3，新增 `4xx: 1`，没有 `6xx`。

[原作业](./ch06_assignment.py)（均为选练，推荐 `parse_log_file`、`Timer`、`db_transaction`） · [展开原讲义](./full.md) · [复习卡](./review.md)
