# Ch09 · itertools + functools：组合数据流与缓存函数结果

图书、外设、图书依次入库。要看连续到货批次，还是汇总所有图书？`itertools` 用迭代器拼接、取样、分段；`functools` 帮你累积结果、预填折扣率，或复用商品查询结果。

## 速查：itertools 拼接、取样与组合

以下函数从 `itertools` 导入。列表可用 `[:n]`，一般迭代器不支持切片；无限流先限量再转列表。

| 写法 | 解决什么问题 | 例子或边界 |
| --- | --- | --- |
| `chain(*batches)` | 依次串联，不像列表 `+` 那样建中间列表 | `list(chain([1], [], [2]))` → `[1, 2]` |
| `chain.from_iterable(batches)` | 逐批读取，展平一层 | `*batches` 会先耗尽外层生成器 |
| `count(start=1, step=2)` | 无限计数 | 从 1 开始，每次加 2 |
| `islice(stream, n)` | 类似 Java `limit(n)`，最多取前 n 条 | `list(islice(count(1), 3))` → `[1, 2, 3]` |
| `islice(stream, start, stop, step)` | 跳过开头，按步长取到 stop 之前 | `islice(count(), 2, 6, 2)` 产出 `2, 4`；跳过的也被消费 |
| `groupby(rows, key=key)` | 按相邻的相同键分组，返回 `(键, 组迭代器)` | 省略 `key` 按元素本身比较；`ABA` 切成三段 |
| `combinations(items, r)` | 按位置选套餐，不计先后 | 10 选 2 有 45 对；不足 r 个无结果，不按值去重 |
| `permutations(items, r)` | 排列，区分先后 | `permutations('AB', 2)` 产出 AB、BA 两个元组 |
| `product(categories, rates)` | 类目 × 折扣的笛卡尔积，右侧变化最快 | 任一维为空则无结果；`product('AB', repeat=2)` 还包含 AA、BB |
| `accumulate(nums)` | 保留每一步累计值 | `list(accumulate([1, 2, 3]))` → `[1, 3, 6]` |
| `zip_longest(a, b, fillvalue=0)` | 对齐长短不等的序列，不截掉尾部 | `a=[1, 2]`、`b=[3]` 时最后一对是 `(2, 0)` |
| `tee(stream, 2)` | 拆成两路独立读取 | 快的一路领先越多，需要暂存的数据越多 |
| `starmap(pow, pairs)` | 把每条记录解包成多个位置参数 | `list(starmap(pow, [(2, 3), (3, 2)]))` → `[8, 9]` |

组合、排列和笛卡尔积只惰性生成**结果**，会先保存输入池，不能传入无限流。

## 速查：functools 聚合、参数绑定与记忆化

| 写法 | 解决什么问题 | 例子或边界 |
| --- | --- | --- |
| `reduce(fn, rows, initial)` | 反复计算 `fn(累计值, 当前项)`，返回最终值 | `reduce(mul, [], 1)` → `1`；省略初值则用首项，空时抛 `TypeError` |
| `operator.add`、`operator.mul`、`operator.or_` | 加、乘、按位或的函数形式 | `reduce(operator.or_, [1, 4], 0)` → 权限掩码 `5` |
| `partial(fn, *args, **kwargs)` | 预填参数，生成偏函数 | `partial(operator.mul, 0.8)(100)` → `80.0`；需额外校验就写闭包 |
| `@lru_cache(maxsize=128)` | 缓存函数结果，满时淘汰最久未使用项 | 默认 128 条，不是过期秒数 |
| `@cache` | 无上限记忆化 | 即 `@lru_cache(maxsize=None)`，只宜用于键空间可控的场合 |
| `f.cache_info()` | 查看命中、未命中、容量、现存条数 | 依次是 `hits`、`misses`、`maxsize`、`currsize` |
| `f.cache_clear()` | 清缓存并重置计数 | 测试前或静态目录更新后调用 |
| `@singledispatch` | 按第一个实参的类型分派，不按整套签名重载 | `@render.register(int)` 注册整数版本 |

有 `sum`、`min`、`max`、`math.prod` 或 `''.join` 就优先用，`reduce` 留给自定义累积。

## 经典写法：用 groupby 找连续故障

探测结果中 `E` 表示出错，`O` 表示正常。要看故障持续几个采样点，不能打乱时间顺序。

```python
from itertools import groupby

runs = [(status, sum(1 for _ in group))
        for status, group in groupby('EEOEEE')]
print(runs)  # [('E', 2), ('O', 1), ('E', 3)]
```

各组与外层共享迭代器。外层推进，上一组未读部分就丢了。只数一次可直接消费；要保留或复用，在当前轮做 `list(group)`。

> **Python 思路**：Java 的 `Collectors.groupingBy` 按键归桶，Python 的 `groupby` 按连续段切分。把上面的 `runs` 直接转成 `dict`，后一个 `E` 会覆盖前一个，只剩 3。乱序数据要全局归桶且保留键首次出现顺序，用 `defaultdict(list)` 逐条追加；要按键输出，再考虑排序分组。

## 经典写法：用 lru_cache 验证热点查询

![缓存容量为 2 时，按 ABACB 查价，第三次命中 A，第四次存入 C 时淘汰 B；另查 X 抛出的异常不进缓存。](../../web/assets/diagrams/ch09.svg)

给静态价目表加缓存，无须手写 Java `Map` 管理淘汰顺序。看命中计数比测耗时更直接：

```python
from functools import lru_cache

catalog = (('A', 80), ('B', 15), ('C', 60))

@lru_cache(maxsize=2)
def price(sku):
    for code, amount in catalog:
        if code == sku:
            return amount
    raise KeyError(sku)

print([price(s) for s in 'ABACB'])  # [80, 15, 80, 60, 15]
print(price.cache_info())  # CacheInfo(hits=1, misses=4, maxsize=2, currsize=2)
```

第三次请求命中 A，插入 C 时就淘汰了 B，最后查 B 要重算。递归 `fib(n)` 也可用无界缓存让每个子问题只算一次，调用次数从指数级降至线性。

实参必须可哈希，不能传列表、字典，元组成员也须可哈希。只缓存同参结果稳定、无副作用的函数。命中返回同一对象，别改写缓存里的字典。进程内缓存不感知数据库更新；并发未命中可能重复执行，不能靠它防止重复扣款。

## 例题：合并多仓商品，按类目盘点

输入若干批 `(类目, 单价分, 库存件数)`，每行一个不同商品。按类目升序输出 `(商品数, 总库存, 库存总值分, 最高单价分)`。同类可能跨批，零库存商品仍计入商品数和最高价；没有商品返回 `{}`。

串起批次后，`sorted` 与 `groupby` 用同一取键函数。A 类总值应为 `80 × 3 + 100 × 0 = 240` 分，最高价仍是 100 分。

```python
from itertools import chain, groupby
from operator import itemgetter

def report(batches):
    category = itemgetter(0)
    rows = sorted(chain.from_iterable(batches), key=category)
    result = {}
    for key, group in groupby(rows, key=category):
        items = list(group)
        stock = sum(n for _, _, n in items)
        value = sum(p * n for _, p, n in items)
        result[key] = (len(items), stock, value, max(p for _, p, _ in items))
    return result

batches = [[('A', 80, 3), ('B', 15, 2)], [], [('A', 100, 0)]]
print(report(batches))  # {'A': (2, 3, 240, 100), 'B': (1, 2, 30, 15)}
print(report([]))       # {}
```

排序需要全量读入，最坏耗时 `O(n log n)`。若上游已保证**跨批也按类目有序**，可以去掉 `sorted`，逐组处理；只保证各批内部有序还不够。

## 自测

**选做**：把价目表缓存容量改为 3，从空缓存开始查 `ABACB`，再连续两次查不存在的 `X`，每次捕获 `KeyError` 后继续。验收：前五次价格不变，两次异常，最终 `hits=2, misses=5, currsize=3`。为什么第二次查 X 仍然未命中？

原题均为选练，推荐 `group_by_category`（§9.2）、`query_product`（§9.7）、`category_report`（§9.9）。

[原作业](./ch09_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
