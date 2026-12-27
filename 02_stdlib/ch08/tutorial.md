# Ch08 · collections：Counter / defaultdict / deque / namedtuple

值班时看到 `/pay` 连报三次错，你得能回答：几个 IP 受影响？哪类错误比昨天多？最后两次失败是什么？这三个问题分别需要去重、计数和保留顺序，不能从一张状态码频次表反推出所有答案。

标准库 `collections` 在 `dict`、`list`、`tuple` 之外提供专用容器。选型先看一条新日志到达时，要给哪个键加一、往哪组追加、淘汰哪条旧记录。把这些规则写进容器，循环就只剩业务判断。

## 速查：Counter 计数、排行与差值（§8.1–8.3）

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `Counter(x.status for x in logs)` | 对可迭代对象里的每个可哈希元素计数 | `Counter([500, 200, 500])` 中 `500` 有 2 次；生成器不建中间列表 |
| `Counter({500: 3})` | 从已有频次表初始化 | 值是次数；字符串键也可写 `Counter(error=3)` |
| `c[k]` | 读次数，或用 `c[k] += 1` 累加 | 缺键读出 `0`，不插入；`c.get(k)` 则返回 `None` |
| `c.update(batch)` | 合并一批事件或计数，原地累加而非覆盖 | `c.update({500: 2})` 给原次数加 2 |
| `c.total()` | 校验总次数，等价于 `sum(c.values())` | `len(c)` 数的是键，包含计数为零的键 |
| `c.most_common(n)` | 取频次降序的 Top-N，平局按首次出现顺序 | `Counter("baab").most_common(1)` → `[('b', 2)]`；传 `0` 得 `[]`，省略或超出键数取全部 |
| `c.elements()` | 把整数频次展开为迭代器 | `list(Counter(a=2, b=-1).elements())` → `['a', 'a']` |
| `a + b`、`a - b` | 按键求和或求增量，返回新计数器 | 两者都只保留正数；下降和持平的键从差集消失 |
| `a.subtract(b)` | 原地做减法，保留零和负数 | 要保留原值，先 `delta = a.copy()` 再减 |
| `a & b`、`a \| b` | 多重集交、并：各键取最小值、最大值 | 同一键分别有 2、3 次，交为 2、并为 3，不是 5；只留正数 |

## 速查：defaultdict 分组与去重（§8.4–8.5）

Java 的 `computeIfAbsent` 在调用处指定如何建组；`defaultdict` 把无参工厂放在声明处。传 `list`，每个新键各建一份列表。传 `[]` 会直接报 `TypeError`，因为实例不可调用。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `groups = defaultdict(list)` | 按状态码收集明细，保留重复和顺序 | `groups[log.status].append(log)`；普通字典可用 `d.setdefault(k, []).append(x)`，但每次都先构造 `[]` |
| `seen = defaultdict(set)` | 按路径去重，统计独立 IP 数（本章的 UV 口径） | `seen[path].add(ip)`；`len(seen[path])` 数不同 IP，不是请求数（PV） |
| `counts = defaultdict(int)` | 缺键从 0 开始累计 | `counts[path] += size` 累加字节数；只数次数、要排行时用 `Counter` |
| `index = defaultdict(dict)` | 分组内再按键查找 | `index[path][ip] = log` 只留该组合最后一次记录 |
| `groups.get(k, [])` | 只读查询，不创建空组 | `groups[k]` 缺键时会调用工厂并写入；`k in groups` 不会 |
| `dict(groups)` | 对外返回普通字典，关闭自动建键 | 浅拷贝，组内列表仍共享；集合要转成数量或列表才能直接编码为 JSON |

## 速查：deque 双端队列与窗口（§8.6–8.7）

`deque` 类似 Java `ArrayDeque`，两端增删都是 O(1)。`list.pop(0)` 每次要搬移后续元素，逐个取空是 O(n²)；频繁随机访问则用 `list`，因为 `deque` 越靠中间索引越慢，最坏 O(n)。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `q = deque(maxlen=n)` | 滚动保留最近 n 条 | 不足 n 条全留；`n=0` 不留数据；省略 `maxlen` 不限长 |
| `q.append(x)`、`q.appendleft(x)` | 右端进保持时间正序；左端进让最新在前 | 满时挤掉另一端。容量 2，依次左插 1、2、3，`list(q)` → `[3, 2]` |
| `q.popleft()`、`q.pop()` | 弹出并返回左端、右端元素 | 配合右入，分别是 FIFO 队列、LIFO 栈；空队列弹出抛 `IndexError` |
| `q.extend(xs)`、`q.extendleft(xs)` | 批量右插或逐个左插 | 空队列 `extendleft([1, 2])` 后是 `[2, 1]` |
| `q.rotate(n)` | 循环移动，轮换处理顺序 | `[1, 2, 3]` 右转 1 步得 `[3, 1, 2]`，负数左转 |

## 速查：namedtuple 记录与相邻工具（§8.8、延伸）

`namedtuple` 像轻量 Java `record`，但仍是元组，按位置和值判等。需要字段类型注解可用 `typing.NamedTuple`；要自定义初始化、方法或按类区分相等性，可用 `@dataclass(frozen=True)`。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `Log = namedtuple("Log", "ip path status")` | 定义带字段名的元组类型 | `x = Log("a", "/", 200)` 后 `x.ip == x[0]`，且 `x == ("a", "/", 200)` |
| `Log(**row)` | 按字典键名解包构造 | 本例缺字段或多字段都报 `TypeError`；按列顺序构造用 `Log._make(row_values)` |
| `x._replace(status=503)` | 保留原记录，返回改过字段的新记录 | 直接给 `x.status` 赋值抛 `AttributeError`；字段值都可哈希时记录才能作字典键 |
| `x._asdict()` | 以字段名为键导出普通字典 | `Log._fields` 给出字段顺序 `('ip', 'path', 'status')` |
| `ChainMap(cli, user, defaults)` | 分层查配置，不合并复制 | 从左往右找，写入只改第一层 |
| `OrderedDict.move_to_end(d, k)` | 把访问过的键移到末尾 | 常写 `d.move_to_end(k)`，用 `d.popitem(last=False)` 淘汰首项；只要插入顺序，普通 `dict` 就够 |

## 经典写法：区分告警增量与完整报表

Java 常用 `Map.merge` 逐项累计。Python 可以先筛出错误，再用两种减法回答不同问题：告警只看增长，复盘还要看下降和持平。

![同样一对 Counter，减号只留下正增量，subtract 还保留下降和持平的项。](../../web/assets/diagrams/ch08.svg)

```python
from collections import Counter

today = Counter(s for s in [200, 404, 500, 500, 503] if s >= 400)
yesterday = Counter({404: 3, 500: 1, 503: 1})
growth = today - yesterday
delta = today.copy()
delta.subtract(yesterday)
print(dict(growth))                 # {500: 1}
print(404 in growth, growth[404])   # False 0
print(dict(delta))                  # {404: -2, 500: 1, 503: 0}
```

> **Python 思路**：先确定“没有这个键”的含义。`Counter` 缺键读零，`defaultdict` 下标读取会建组，普通 `dict` 下标读取抛 `KeyError`。如果要区分“没有记录”和“恰好零次”，用 `in` 判断。

## 例题：一次遍历生成值班日报（§8.9）

输入是按时间从旧到新的 `(IP 代号, 路径, 状态码)` 流，只能遍历一次。输出总请求数、状态码分布、访问最多的两个 IP、各路径 UV、最近两条路径（旧到新）和最近两次错误的状态码（新到旧，`status >= 400`）。空流也要返回全部字段。

```python
from collections import Counter, defaultdict, deque, namedtuple

Log = namedtuple("Log", "ip path status")

def report(rows):
    statuses, ips = Counter(), Counter()
    seen = defaultdict(set)
    paths, errors = deque(maxlen=2), deque(maxlen=2)
    for row in rows:
        log = Log._make(row)
        statuses[log.status] += 1
        ips[log.ip] += 1
        seen[log.path].add(log.ip)
        paths.append(log.path)
        if log.status >= 400:
            errors.appendleft(log.status)
    return {
        "total": statuses.total(), "status_counts": dict(statuses),
        "top_ips": ips.most_common(2),
        "path_uv": {p: len(visitors) for p, visitors in seen.items()},
        "latest_paths": list(paths), "error_codes": list(errors),
    }

rows = [("b", "/pay", 500), ("a", "/pay", 404),
        ("b", "/pay", 503), ("a", "/cart", 200)]
print(report(iter(rows)))
print(report([]))
```

核对：共 4 条，`500、404、503、200` 各 1 次。两个 IP 各访问 2 次，先出现的 `b` 排在 `a` 前。`/pay` 有 3 次请求但 UV 为 2，`/cart` 的 UV 为 1。最近路径是 `['/pay', '/cart']`，错误是 `[503, 404]`：最后一次成功请求不占错误窗口。空流总数为 `0`，其余字段分别为空字典或空列表。

两个窗口占用固定空间，但精确 UV 要记住每个不同的 `(路径, IP)` 组合。若只存最近两条日志再统计，既会漏掉早期访客，也可能找不齐两条错误。

## 自测

**选做 · Lab**：改造例题，按路径各保留最近两个错误码，仍然最新在前，无错误的路径不建组。输入 `[("a", "/x", 500), ("b", "/y", 404), ("a", "/x", 502), ("c", "/z", 200), ("b", "/x", 503)]`，应得 `{'/x': [503, 502], '/y': [404]}`。提示：用 `defaultdict(lambda: deque(maxlen=2))` 让每条路径独享窗口。

[原作业](./ch08_assignment.py)（均为选练，推荐 `status_diff`、`group_by_status`、`build_daily_report`） · [展开原讲义](./full.md) · [复习卡](./review.md)
