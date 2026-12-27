# Ch03 · 控制流、推导式、迭代器与生成器

运营要一份能反复查看的商品清单，值班同事却只要 10 GB 日志里第一条故障的行号和故障总数。两者都要筛选，但前者适合用推导式直接生成列表，后者只需逐行读一次。假如先遍历文件找首条，再从同一位置开始计数，就会少算一条。

## 谁在推动数据流？

`for` 先用 `iter()` 取得游标，再反复调用 `next()`。Java 常用 `hasNext()` 预判；Python 在游标耗尽时抛出 `StopIteration`，由 `for` 自动处理。**生成器也是迭代器**：调用含 `yield` 的生成器函数只得到游标，函数体还没执行。下游每要一个结果，上游才继续找下一条匹配记录。

![每次 next(it) 都让 errors 从上次停下的地方往后读，直到遇到一行含 ERROR 的日志或读完输入。](../../web/assets/diagrams/ch03.svg)

## 速查：筛选、配对与控制流

| 写法 | 解决什么问题 | 例子或边界 |
| --- | --- | --- |
| `[f(x) for x in xs if ok(x)]` | 先遍历、再过滤、最后变换 | `[x * 2 for x in range(4) if x > 1]` → `[4, 6]` |
| `[a if cond(x) else b for x in xs]` | 每项二选一，保留原数量 | `['低' if p < 200 else '高' for p in [99, 200]]` → `['低', '高']` |
| `{k: v for k, v in pairs}` | 构建键值索引 | 重复键以后一个值为准 |
| `{x for row in rows for x in row}` | 按外层、内层顺序展开并去重 | 换成 `[x for row in rows for x in row]` 保留顺序和重复项 |
| `for x in xs:`、`else:` | 循环自然耗尽时执行 `else` | 空输入也执行；`continue` 只跳过本轮，`break`、`return` 或异常退出则不执行 |
| `while ready():`、`else:` | 条件变假时走收尾分支 | 初次就为假也进入 `else`；`break` 跳过它 |
| `enumerate(xs, start=1)` | 同时取序号和元素，无需下标 | 默认从 0 开始；先编号再过滤才保留原行号 |
| `zip(names, prices)` | 惰性配对平行数组 | `list(zip('abc', [1, 2]))` → `[('a', 1), ('b', 2)]`，按最短截断 |
| `zip(a, b, strict=True)` | 要求两列等长 | 迭代到长度不符处抛 `ValueError`；要补齐用 `itertools.zip_longest(a, b, fillvalue=None)` |
| `first, *rest = it` | 拆出首项，把余项全部收进列表 | 单项时 `rest` 为 `[]`，空输入抛 `ValueError`；大流只取首项用 `next` |
| `zip(*pairs)` | 调用处用 `*` 展开参数，把行转回列 | `list(zip(*[('a', 1), ('b', 2)]))` → `[('a', 'b'), (1, 2)]` |

## 速查：惰性求值与消费边界

| 写法 | 解决什么问题 | 例子或边界 |
| --- | --- | --- |
| `iter(xs)` | 从可迭代对象（Iterable）取得迭代器（Iterator） | 列表、字符串、字典和 `range` 可反复取新游标；迭代器满足 `iter(it) is it` |
| `next(it, None)` | 调用游标的 `__next__()` 取一项，耗尽返回默认值 | 省略默认值则抛 `StopIteration`；元素可能为 `None` 时可用独立的 `object()` 作标记 |
| `map(f, xs)`、`filter(ok, xs)` | 惰性变换、过滤 | 和 `zip`、`enumerate` 一样返回一次性迭代器，通常不能下标访问或切片 |
| `yield x`、`yield from xs` | 交出一项并保留局部状态，或委托给另一个可迭代对象 | 下次从暂停处继续；生成器里的 `return` 结束迭代，不产出该值 |
| `(f(x) for x in xs if ok(x))` | 单次遍历的惰性变换 | 只在取值时筛选和计算；作为唯一实参可省自身括号 |
| `sum(1 for x in xs if ok(x))` | 统计匹配数，不保存中间列表 | 空流为 `0`；`min(xs, default=None)`、`max(xs, default=None)` 也只需一遍 |
| `any(xs)`、`all(xs)` | 只问是否存在、是否全部满足 | 分别遇真、遇假即停；`any([])` 为 `False`，`all([])` 为 `True` |
| `list(it)`、`''.join(parts)` | 物化剩余元素或拼成完整字符串 | `it = iter([1])` 后连续两次 `list(it)` 分别得 `[1]`、`[]` |
| `sorted(it, key=lambda p: p['price'], reverse=True)[:n]` | 按价格降序取前 n 项 | 排序本身已读完并生成列表，切片不省排序内存；大流取少量最高价可用 `heapq.nlargest` |

## 经典写法：从 ERP 报价里选候选商品

Java 的 `filter().map().toList()` 对应列表推导式。业务要求报价逐项对齐、严格低于 200 元才入选。把过滤条件放在 `for` 后；如果只是换标签、不删商品，就把条件表达式放在 `for` 前。

```python
names = ['键盘', '鼠标', '支架']
prices = [599, 159, 200]
pairs = list(zip(names, prices, strict=True))
print([name for name, price in pairs if price < 200])  # ['鼠标']
print(['入选' if price < 200 else '原价' for _, price in pairs])
# ['原价', '入选', '原价']
```

这里要读两遍，才把 `zip` 变成列表。别在推导式里写 `result.append(x)`：它返回 `None`，会额外造出一列 `None`。只为执行动作就用普通循环。

## 经典写法：用 for-else 找首个可用节点

按优先级探查节点，命中就停止，全部不可用才降级。`else` 与 `for` 对齐，替代 Java 中循环外的 `found` 标志。若只要布尔结果，用 `any()` 即可。

```python
def route(nodes):
    for name, healthy in nodes:
        if healthy:
            break
    else:
        return '本地缓存'
    return f'转发至 {name}'

print(route([('主库', False), ('备库', True)]))  # 转发至 备库
print(route([]))  # 本地缓存
```

## 例题：一遍日志同时报首行和总数

输入是只能向前读的日志行。按大小写精确匹配子串，找出同时含 `ERROR` 和 `redis` 的行，返回 `(首个匹配的原始行号, 匹配行数)`，行号从 1 开始。样例第 2、4 行命中，应得 `(2, 2)`；无匹配或空流应得 `(None, 0)`。

先给原始行编号，再用 `yield` 过滤错误，最后让生成器表达式只留下 Redis 故障的行号。取走第一项后，游标就停在这次匹配处，总数要把它加回来。

```python
def errors(lines):
    for number, line in enumerate(lines, 1):
        if 'ERROR' in line:
            yield number, line


def redis_report(lines):
    hits = (n for n, line in errors(lines) if 'redis' in line)
    first = next(hits, None)
    if first is None:
        return None, 0
    return first, 1 + sum(1 for _ in hits)


logs = iter(['INFO ok', 'ERROR redis timeout', 'ERROR db', 'ERROR redis down'])
print(redis_report(logs))                     # (2, 2)
print(redis_report(iter(['WARN redis'])))     # (None, 0)
print(redis_report(iter([])))                 # (None, 0)
```

> **Python 思路**：先看下游需要多少数据。只找首条时，`next` 可以提前停；要精确总数就得读到末尾，但不必保存每条命中。实际读文件时，在 `with open(...)` 内把文件对象直接交给 `redis_report`，别先 `readlines()`。这样额外空间取决于当前行的长度，而非日志总行数。

## 自测

**选做 Lab：满两条即告警。** 把例题改成只返回前两个命中行号，不足两个就返回已有的。输入 `it = iter(['ERROR redis a', 'INFO ok', 'ERROR redis b', 'ERROR redis c'])`，期望 `[1, 3]`，随后 `next(it)` 必须仍是 `'ERROR redis c'`。这一步能识别先读完再切片的实现。

原题均为选练，推荐 `find_first_error`、`top_n_by_price`、`iter_error_lines`。 [原作业](./ch03_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
