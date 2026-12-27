# Ch02 · 数据结构：list / tuple / dict / set

同一批商品，首页排榜用 `list` 保留顺序和重复项，价格区间用 `tuple` 固定最低、最高两个位置，客服按 SKU 查价用 `dict`，仓库核对缺货 SKU 用 `set`。选容器先问：同一个值再出现时，该保留、覆盖还是去重？

## 速查：list 的增删改查、切片与排序

`list` 类似 Java `ArrayList`。下表各行独立，设 `a = [30, 10, 20]`。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `list(xs)`、`len(a)` | 转列表、取长度 | `len(a)` → `3`；空列表写 `[]` |
| `a[i]`、`a[i] = x` | 按位置读、替换 | `a[-1]` → `20`；越界抛 `IndexError` |
| `x in a`、`a.index(x)`、`a.count(x)` | 查存在、首次位置、次数 | 线性查找；`index` 找不到抛 `ValueError` |
| `a.append(x)`、`a.extend(xs)` | 尾部追加一项、多项 | 传 `[4, 5]`，前者加一个子列表，后者加两个数 |
| `a.insert(i, x)`、`del a[i]` | 在位置 i 前插入、按位置删除 | `a.insert(0, 9)` 插到最前，须搬移后续元素 |
| `a.pop(i)`、`a.remove(x)` | 按位置弹出并返回、按值删首项 | `a.pop()` → `20`；`remove` 找不到抛 `ValueError` |
| `a[start:stop:step]` | 左闭右开切片，越界截断 | `a[1:99]` → `[10, 20]`；`a[2:1]` → `[]` |
| `a[:n]`、`a[-2:]`、`a[::2]`、`a[::-1]` | 取前 n 项、末两项、隔项取、反转 | 不同于 Java `subList` 视图，切片是新列表，元素仍共享 |
| `[x for x in a if x >= 20]` | 列表推导式，保序过滤 | 得 `[30, 20]` |
| `sorted(a, reverse=True)`、`a.sort()` | 新建降序列表、原地升序排序 | 前者不改 `a`；后者返回 `None` |
| `min(rows, key=f)`、`max(rows, key=f)` | 按键找最小、最大记录 | 并列取首条；空输入抛 `ValueError`，可传 `default=None` |

## 速查：tuple 的打包与解包

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `(x,)`、`tuple(xs)` | 固定一组有序的值，不允许替换元素 | `(1)` 是整数，`(1,)` 才是元组；内部的列表仍可改 |
| `return min(prices), max(prices)` | 返回非空列表的价格区间 | `low, high = bounds(prices)` 解包；需字段名可用 `namedtuple` 或 `dataclass` |
| `a, b = b, a`、`first, *rest = xs` | 交换变量、拆出首项 | `rest` 收集剩余项为列表；无星号时数量须匹配 |
| `d[(year, month)]` | 用组合键查月报 | 元组各项都可哈希才能当键；含列表的元组不行 |

## 速查：dict 的索引、分组与聚合

Python 3.7 起，`dict` 保证按插入顺序遍历，更接近 `LinkedHashMap`。查键平均 O(1)，更新已有键不会把它移到末尾。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `dict(price=99)`、`d[k] = v`、`d.update(other)` | 建表、写单键、批量合并 | 同键后值覆盖前值 |
| `d[k]`、`d.get(k, default)` | 用 `dict.get` 读取可选字段 | 索引缺键抛 `KeyError`；`get` 缺键返回默认值，已有键映射到 `None` 时不会改用默认值 |
| `k in d`、`d.keys()`、`d.values()`、`d.items()` | 查键、遍历键、值、键值对 | `for k in d` 遍历键；`for k, v in d.items()` 同取值 |
| `del d[k]`、`d.pop(k, None)` | 删除、删除并返回旧值 | 缺键时前者报错，后者返回 `None`；`d.clear()` 清空 |
| `{p['sku']: p['price'] for p in rows}` | 字典推导式建查价索引 | 末尾可加 `if p['stock'] > 0`；重复 SKU 留最后一个价格 |
| `groups.setdefault(k, []).append(p)` | 普通字典按键分组 | 返回已有列表，缺键先存入 `[]`；`get` 不会存回 |
| `defaultdict(list)` | 缺键时才建列表 | `groups[k].append(p)` 触发工厂 `list`，`get` 不触发 |
| `defaultdict(int)`、`defaultdict(float)` | 按键累加 | `totals[k] += amount` 从 `0` 或 `0.0` 起算；转 `dict(totals)` 后读取不再造键 |

## 速查：set 的去重与集合运算

`set` 类似 `HashSet`，元素必须可哈希，不保证遍历顺序。设 `a = {1, 2}`、`b = {2, 3}`。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `set()`、`set(xs)`、`x in s` | 建空集合、去重、快速判断成员 | `{}` 是空字典；成员查询平均 O(1) |
| `{p['sku'] for p in rows if p['stock'] > 0}` | 集合推导式提取有货 SKU | 只要类目就写 `{p['category'] for p in rows}` |
| `list(dict.fromkeys(xs))` | 去重并保留首次出现顺序 | `[2, 1, 2]` → `[2, 1]`；`list(set(xs))` 不保证顺序 |
| `s.add(x)`、`s.update(xs)` | 加一个、批量加 | 重复加入无影响；没有按位置修改，替换要先删再加 |
| `s.discard(x)`、`s.remove(x)` | 删除元素 | 不存在时前者忽略，后者抛 `KeyError` |
| `a & b`、`a \| b`、`a - b` | 交集、并集、差集，均返回新集合 | `全部SKU - 有货SKU` 得缺货项，不改原集合 |
| `a ^ b`、`a <= b` | 找仅在一侧的项、判断子集 | `sorted(a ^ b)` → `[1, 3]`；`a <= b` → `False` |
| `frozenset(xs)` | 把无序组合用作字典键 | 不可变、可哈希；适合按标签组合查配置 |

## 经典写法：先叠加筛选条件，再取高价前 N 名

`key` 类似 Java `Comparator.comparing` 的取值函数：从一条记录提取比较值。`lambda` 只能写一个表达式，复杂规则用 `def`。排序稳定，同价保留上架顺序。

```python
def top_names(rows, n, min_price=None, category=None, in_stock_only=False):
    selected = (
        p for p in rows
        if (min_price is None or p['price'] >= min_price)
        and (category is None or p['category'] == category)
        and (not in_stock_only or p['stock'] > 0)
    )
    ranked = sorted(selected, key=lambda p: p['price'], reverse=True)
    return [p['name'] for p in ranked[:n]]

rows = [dict(name='笔', price=3, category='文具', stock=2),
        dict(name='本', price=8, category='文具', stock=1),
        dict(name='包', price=90, category='箱包', stock=0)]
print(top_names(rows, 3, min_price=0, in_stock_only=True))  # ['本', '笔']
print(top_names(rows, 1), [p['name'] for p in rows])  # ['包'] ['笔', '本', '包']
```

`n` 约定非负，传 `0` 得空列表。生成器把符合条件的记录逐条交给 `sorted`，不必每筛一次就复制列表。

> **Python 思路**：用 `None` 表示未传，`if min_price` 会忽略有效的 `0`。默认值在定义时只求值一次，若向默认参数 `tags=[]` 追加标签，不同请求就会共享数据。用 `tags=None`，函数内写 `if tags is None: tags = []`。

## 例题：每类的最低价商品与库存货值

输入按上架顺序排列，每行是 `(类目, SKU, 单价分, 库存)`。返回每类最便宜的 SKU 和库存货值 `Σ(单价 × 库存)`。同价取先上架的，缺货照常比价。空输入返回 `({}, {})`。

同类记录未必相邻。按类目收集报价并累加货值，再对每组用 `min` 取整条报价，不必排序。

![按类目分组后，最低价和库存货值各算一次。D 和 A 同价，先入组的 D 胜出。](../../web/assets/diagrams/ch02.svg)

```python
from collections import defaultdict

def summarize(rows):
    offers = defaultdict(list)
    totals = defaultdict(int)
    for category, sku, price, stock in rows:
        offers[category].append((sku, price))
        totals[category] += price * stock
    cheapest = {}
    for category, items in offers.items():
        sku, _ = min(items, key=lambda item: item[1])
        cheapest[category] = sku
    return cheapest, dict(totals)

rows = [('书', 'B', 800, 2), ('杯', 'C', 600, 0),
        ('书', 'D', 500, 3), ('书', 'A', 500, 1)]
cheapest, totals = summarize(rows)
print(cheapest, totals)  # {'书': 'D', '杯': 'C'} {'书': 3600, '杯': 0}
print(summarize([]))     # ({}, {})
```

书的货值为 `800×2 + 500×3 + 500×1 = 3600` 分。D 比 A 先入组。总时间和空间均为 O(n)；若不需要明细，可只存各类最低报价，遇到**严格更低**的价格才替换。

## 自测

**选做**：把例题改为只在有货商品中选最低价，整类缺货时仍保留类目，SKU 记为 `None`。沿用上面的 `rows`，应得到 `({'书': 'D', '杯': None}, {'书': 3600, '杯': 0})`。提示：从哪张表遍历类目，才不会漏掉杯子？

[原作业](./ch02_assignment.py)（均为选练）：`get_top_products_by_price`、`group_by_category`、`filter_products`。另见 [展开原讲义](./full.md) · [复习卡](./review.md)。
