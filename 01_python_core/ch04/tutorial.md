# Ch04 · 函数：一等公民、闭包、可变参数、装饰器与缓存

商品要试算两套优惠，查价超时还要重试。Python 的函数是**一等公民**：能赋值、存进字典、作为参数或结果传递。把折扣策略传给业务函数，由它决定何时调用；把重试包在外面，调用方仍按原签名查价。

## 速查：函数、闭包与可变参数（§4.1–4.3）

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `rule = abs` | 保存函数对象，稍后调用 | `rule(-3)` → `3`；`rule = abs(-3)` 存的是整数 |
| `[fn(p) for p in prices]` | 高阶函数接收策略，批量试算 | 内置或自定义函数均可；生成新列表，空输入得 `[]` |
| `lambda p: max(p - 20, 0)` | 临时传入短规则 | 只能写一个表达式；多步判断、异常处理用 `def` |
| `return inner` | 工厂返回记住外层变量的函数 | `return inner()` 会当场执行，返回执行结果 |
| `nonlocal count` | 在内层重新绑定外层函数的变量 | 写 `count += 1` 前声明；只读或 `records.append(x)` 不需要 |
| `lambda p, t=t: p - t` | 用默认值固定本轮减额 | 闭包晚绑定：省略 `t=t`，循环后调用都会读到最后的 `t` |
| `def f(a, /, b, *args, c, **kwargs):` | 限定传参方式 | `a` 只按位置，`b` 均可，`c` 只按名；不收额外位置参数时用裸 `*` 分隔 |
| `*args` | 定义时把多余位置参数收成元组 | 购物车合计用 `sum(args)`；无商品时 `args == ()`，总价为 `0` |
| `**kwargs` | 定义时把多余关键字参数收成字典 | `page=2` → `{'page': 2}`；未传则为 `{}` |
| `f(*items, **options)` | 调用时展开两类实参 | `f(*[1, 2], **{'c': 3})` 即 `f(1, 2, c=3)`；直接传列表只占一个位置 |
| `{'ok': True, 'data': data, **meta}` | 铺平响应元数据 | 重名时字典合并以后者为准，调用传参则报 `TypeError` |

## 经典写法：用闭包生成满减策略

内层函数连同它捕获的外层变量组成**闭包**。工厂每次返回的券各自记住门槛和减额。Java 要求捕获的局部变量 effectively final；Python 可用 `nonlocal` 重新绑定。

```python
def coupon(threshold, off):
    def apply(price):
        return price - off if price >= threshold else price
    return apply

def preview(rule, /, *prices, **meta):
    return {"ok": True, "data": [rule(p) for p in prices], **meta}

rules = {"普通": coupon(200, 30), "大额": coupon(500, 80)}
print(preview(rules["普通"], *[199, 200, 600], page=1))
print(rules["大额"](600))  # 520
```

`coupon(200, 30)` 创建券，`rules["普通"]` 取券，`rule(p)` 用券。输出的 `data` 是 `[199, 170, 570]`，恰好到门槛也减。

## 装饰器展开：定义时包装，调用时执行

和 Spring 注解不同，`@deco` 不需要代理框架。它等价于定义原函数后执行 `f = deco(f)`：名字 `f` 改指向包装函数，闭包保留原函数。

![两次调用 shipping("本地") 都返回 0，但只有第一次未命中缓存，原函数只执行一次。](../../web/assets/diagrams/ch04.svg)

`@retry(times=3)` 展开为 `f = retry(times=3)(f)`。第一对括号调用**工厂**，保存次数并返回装饰器；第二对把原函数交给**装饰器**，得到 `wrapper`。执行 `f("A")` 才进入第三层 `wrapper`。

## 速查：包装、观测与缓存（§4.4–4.6）

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `@functools.wraps(fn)` | 保留 `__name__`、`__doc__` | 框架可沿 `__wrapped__` 检查原签名 |
| `return fn(*args, **kwargs)` | 原样转发实参及结果 | 用 `def wrapper(*args, **kwargs):` 接收；漏写 `return` 得 `None` |
| `wrapper.call_count += 1` | 用函数属性计次 | 装饰时设 `wrapper.call_count = 0`，调用前递增则失败也算 |
| `time.perf_counter()` | 测耗时（秒） | 装饰时设 `wrapper.records = []`；调用前记 `start`，在 `finally` 里把 `time.perf_counter() - start` 追加到列表 |
| `if args not in cache:` | 用位置参数元组判断是否需要计算 | 所有元素都须可哈希；用成员判断才能正确缓存 `0`、`None` |
| `@functools.lru_cache(maxsize=128)` | 超限淘汰最久未用项 | 支持关键字参数；传法不同可能分键。线程安全，但并发未命中仍可能重复计算 |
| `@functools.cache` | 不限制条数的记忆化 | 等价于 `lru_cache(maxsize=None)`；只适合键空间可控的场景 |
| `f.cache_info()` | 检查缓存效果 | `hits` 命中次数，`misses` 未命中次数，`currsize` 当前条数 |
| `f.cache_clear()` | 主动失效 | 清空该函数的缓存并重置统计；LRU 容量限制不是过期时间 |

## 经典写法：每个函数各有一份缓存

字典放在装饰器里、`wrapper` 外。放在 `wrapper` 里会每次清空；全局共用又只按实参索引，不同函数就可能串值。

```python
from functools import wraps

def remember(fn):
    cache = {}
    @wraps(fn)
    def wrapper(*args):
        if args not in cache:
            wrapper.miss_count += 1
            cache[args] = fn(*args)
        return cache[args]
    wrapper.miss_count = 0
    return wrapper

@remember
def shipping(zone):
    return {"本地": 0, "外地": 12}[zone]

print(shipping("本地"), shipping("本地"), shipping.miss_count)  # 0 0 1
```

这里只收位置参数。原函数抛错则赋值未完成，下次还会计算。服务里优先用有界缓存，价格变动时还要换版本或清缓存。

## 例题：同一批次查价，超时重试、成功复用

**输入**：回放同一版价目表的查询记录，`None` 表示超时。A 的记录为 `[None, 0]`，B 连续超时三次。依次查 A、A、B。只重试超时，最多尝试三次（含首次），成功即返回，耗尽则抛最后一次异常。

**预期**：两次 A 都返回 `0`，第二次不再读记录；B 报 `B:3`。缓存命中 1 次、未命中 2 次、留下 1 条结果。

```python
from functools import lru_cache, wraps

def retry(times):
    if times < 1:
        raise ValueError("至少尝试一次")
    def decorate(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            for attempt in range(1, times + 1):
                try:
                    return fn(*args, **kwargs)
                except TimeoutError:
                    if attempt == times:
                        raise
        return wrapper
    return decorate

records = {"A": enumerate([None, 0], 1), "B": enumerate([None] * 3, 1)}

@lru_cache(maxsize=16)
@retry(times=3)
def price(sku):
    number, value = next(records[sku])
    if value is None:
        raise TimeoutError(f"{sku}:{number}")
    return value

print(price("A"), price("A"))
try:
    print(price("B"))
except TimeoutError as exc:
    print(exc)
info = price.cache_info()
print(info.hits, info.misses, info.currsize)  # 1 2 1
```

> **Python 思路**：从下往上展开为 `price = lru_cache(maxsize=16)(retry(times=3)(price))`，调用则从外往里走。缓存未命中一次，内部可能尝试多次。最后一次超时才用 `raise` 原样抛出。这里只重试幂等读，不能直接照搬到扣款。

## 自测

**选做**：把 B 的记录改成 `[None, None, None, 25]`，首次报错后、读取统计前再查两次 B。应先看到 `B:3`，再得到 `25 25`，最终统计为 `2 3 2`。这验证了异常不会占一个缓存条目。

原题均为选练，推荐 `make_coupon`、`retry`、`memoize`。[原作业](./ch04_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
