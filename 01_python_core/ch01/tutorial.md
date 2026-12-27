# Ch01 · 从 Java 到 Python：工具链、类型与数据处理

一批商品里，`a` 的库存是 `0`，`b` 报了 `null`，`c` 还有 5 件，`d` 没有库存字段。采购只想知道该补哪些货，运维想知道该追哪些上报。**能用一个 `if not stock` 同时回答吗？**

## 先分清解析、校验和业务判断

![json.loads 只负责解析。库存为 0 和库存为 null 都能通过解析，但进入不同的清单。](../../web/assets/diagrams/ch01.svg)

`json.loads` 把 JSON 对象变成 `dict`，把 `null` 变成 `None`。没有传的字段仍然不存在。生产接口还要校验 `sku` 必填、库存只能是非负整数或空值（Ch14）；本章的业务函数接收符合约定的数据。

Java 会在编译时拒绝把字符串传给 `int` 形参。Python 普通函数的注解供人和静态检查器使用，不自动转换参数。看下面两次调用，运算符相同，**决定行为的是值的类型**。

```python
def amount(price: int, qty: int) -> int:
    return price * qty

print(amount(59, 2))
print(repr(amount("59", 2)))  # 故意违反注解：字符串重复两次
```

## 速查：项目里怎么跑

下面是**终端命令**，从仓库根目录执行。网页上的「运行」只执行 Python，不执行这些命令。

| 命令 | 什么时候用 | 执行结果或注意事项 |
|---|---|---|
| `uv python list` | 查看已安装和可安装的解释器 | 本仓库要求 Python 3.11 或更新版本；不是只列本机已装版本 |
| `uv sync --locked` | 按已有锁文件准备环境 | 依赖声明在 `pyproject.toml`，解析结果在 `uv.lock`，安装到 `.venv`。锁文件过期会报错 |
| `uv add httpx` | 新增 HTTP 客户端依赖 | 会改声明和锁文件。本仓库已有 `httpx`，不用重复添加 |
| `uv run python` | 进入项目解释器试一行代码 | 输入 `type(42).__name__` 得到 `'int'`；`exit()` 退出 |
| `uv run python -m labs.demo` | 按模块名运行项目入口 | 对应 `labs/demo.py`。用临时库建单两次，返回同一个 ID |
| `uv run pytest -k TestParseSku 01_python_core/ch01` | 只选拆 SKU 的 4 个测试 | `-k` 匹配测试节点名，不是被测函数名。作业未实现时会有断言失败 |
| `uv run --extra dev ruff check labs/demo.py` | 检查常见代码问题 | 例如未用的导入。`ruff format` 才负责排版 |
| `uv run --extra dev mypy -c 'qty: int = 7'` | 静态核对一行代码的类型 | 这里检查通过。把 `7` 换成 `"7"`，会报告不能把 `str` 赋给 `int` |

`import labs.demo` 首次加载会执行模块顶层语句。把启动逻辑写在 `if __name__ == "__main__":` 下面，直接运行文件或用 `-m` 时才会调用，普通导入不会自动启动演示。

## 速查：值、类型与缺失字段

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `type(x)` | 查看实际类型 | `type(42)` 得到类对象；`type(42).__name__` 才是字符串 `"int"` |
| `isinstance(x, int)` | 判断是否属于某类型或其子类 | `isinstance(True, int)` 是 `True`。接口只允许内置整数时，`type(x) is int` 会排除布尔值 |
| `int(s)` | 把十进制文本转为整数 | `int("007")` → `7`；`int("7.5")` 抛 `ValueError`。纯整数乘法不会按 32 位回绕 |
| `str(x)` | 得到展示用的文本 | `str(7)` → `"7"`；`print(str("007"))` 打印 `007`，不带引号 |
| `repr(x)` | 查看调试表示，区分文本和数字 | `print(repr("007"))` 打印 `'007'`；`print(repr("A\n"))` 打印 `'A\n'`，换行符可见 |
| `x == y` | 比较值是否相等 | `a, b = [], []` 后，`a == b` 为 `True`，`a is b` 为 `False` |
| `x is None` | 判断是否就是 `None` 单例 | `stock = 0` 时，`stock is None` 为 `False`，`not stock` 却为 `True` |
| `if not x:` | 判断空、零或其他假值 | `None`、`False`、`0`、`""`、`[]` 都能进入分支；非空字符串 `"0"` 不会进入 |
| `row["sku"]` | 读取必填字段 | 缺键抛 `KeyError`。键存在但值为 `None` 时仍返回 `None` |
| `row.get("stock")` | 读取可选字段，缺键默认返回 `None` | `{}` 与 `{"stock": None}` 得到相同结果。要分辨两者，先查 `"stock" in row` |

> **Python 思路**：先决定缺键算异常还是合法输入，再选 `[]` 或 `get`。`get("stock", 0)` 会把缺键记成缺货，却不会把已有的 `None` 改成 `0`。

## 经典写法：拆 SKU，再补零

把 `kb-7` 规范化成 `KB-007`。`split` 返回列表，左边两个名字按顺序解包。`*` 后面的 `width` 只能按名字传，调用者不用猜末尾的数字表示什么。

```python
def label(sku: str, *, width: int = 3) -> str:
    prefix, number = sku.split("-", 1)
    return f"{prefix.upper()}-{int(number):0{width}d}"

print(label("kb-7"))
print(label("kb-7", width=5))
```

`0{width}d` 在默认宽度下相当于 `03d`：按十进制显示整数，至少三位，不足补零。`KB-1234` 不截断。`KB-A12` 则会在 `int` 转换时失败；是否接受这种编号应由输入契约决定。

## 速查：从一条记录到一份报告

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `a, b = s.split("-", 1)` | 只在第一个连字符处切开并解包 | `"KB-7-A"` 拆成 `"KB"` 和 `"7-A"`。`"KB7"` 没有分隔符，解包时抛 `ValueError` |
| `return a, b` | 一个函数返回一对值 | 实际返回元组 `(a, b)`；调用方可写 `empty, unknown = split_stock(rows)` |
| `f"{price:.2f}"` | 格式化展示精度 | `price = 75.5` 时得到字符串 `"75.50"`；不改变 `price` 本身，也不规定结算舍入方式 |
| `sep.join(parts)` | 在相邻字符串之间插入分隔符 | `", ".join(["a", "b"])` → `"a, b"`；元素必须是字符串 |
| `[x * 2 for x in xs if x > 0]` | 先过滤再映射，收集成新列表 | `xs = [0, 2, 3]` 得 `[4, 6]`，对应 Stream 的 `filter`、`map`、`toList` |
| `sum(x * 2 for x in xs)` | 边遍历边累加，不先创建列表 | 同样输入得到 `10`；空输入默认返回 `0`。生成器用过一次就耗尽 |
| `len(xs)` | 查询容器里有几项 | `len([0, None])` 为 `2`；生成器通常没有长度 |
| `min(xs)`、`max(xs)` | 取最小值或最大值 | 非空价格列表可以直接取；空列表会抛 `ValueError`，可写 `min([], default=None)` |
| `def collect(items=None):` | 调用者没传集合时，每次创建新集合 | 函数内写 `if items is None: items = []`。默认值写成 `[]` 会在多次调用间共享 |
| `match value:`、`case _:` | 按结构或值分支 | Python 3.10 起支持。`case 0:` 匹配零；无条件的 `case _:` 放在最后 |
| `i += 1` | 累加计数 | 没有 `i++`。需要同时取位置和值时用 `for i, row in enumerate(rows):` |

## 例题：缺货和未上报要分开

输入是开头的四条库存记录，必须保持上报顺序。缺货清单只收 `a`，未上报清单收 `b` 和 `d`。空输入也要返回两张列表。

**观察第 2 和第 4 条**：`null` 和缺键为什么走到同一行？再看第 3 条：程序读到了 `5`，哪张列表发生了变化？

```python
import json

rows = json.loads('''[
    {"sku": "a", "stock": 0},
    {"sku": "b", "stock": null},
    {"sku": "c", "stock": 5},
    {"sku": "d"}
]''')

def split_stock(rows: list[dict]) -> tuple[list[str], list[str]]:
    empty, unknown = [], []
    for row in rows:
        stock = row.get("stock")
        if stock is None:
            unknown.append(row["sku"])
        elif stock == 0:
            empty.append(row["sku"])
    return empty, unknown

print(split_stock(rows))
print(split_stock([]))
```

`b` 的值被解析为 `None`，`d` 用的是 `get` 的默认返回值。`c` 不满足任一条件，两个列表都不变。一次循环就完成了两组分流，写两条列表推导式反而要遍历两次。

## 自测（选做）

把上例改成只返回库存已知的商品种数与合计库存。原输入期望 `(2, 5)`，只有 `a:0` 时是 `(1, 0)`，空输入是 `(0, 0)`。再用仓库 `assets/mock_data/products.json` 检查缺货清单，应只有 `CP-009`。

[原作业](./ch01_assignment.py)只选 `load_out_of_stock_skus` 即可。工具安装和调试细节见[原讲义](./full.md) §1.7–1.9，或用[复习卡](./review.md)自查。
