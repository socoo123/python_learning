# Ch07 · 类型注解与 Pythonic 风格

促销对账时，把订单的 `qty` 写成 `qyt`，IDE 和 mypy 能根据类型注解在合并前报错。可营销系统把数字 `0.1` 发成字符串 `"0.1"`，只能在运行时校验。

Python 没有 Java 的强制编译关卡。即使 `add(a: int, b: int) -> int` 里写了 `return a + b`，传入 `"1"`、`"2"` 仍会拼出 `"12"`。注解不会拦截调用或转换数据。

## 速查：函数签名、容器与判空

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `def price(x: float, currency: str = "¥") -> str:` | 标注参数、默认值和返回值 | `return f"{currency}{x:.2f}"`，`price(5)` → `¥5.00`；无返回值写 `-> None` |
| `ids: list[int] = []` | 给空列表标注元素类型 | 固定两项的异构元组写 `tuple[int, str]` |
| `dict[str, float]` | 键名不固定，值类型一致 | SKU 价格表 `{"KB": 59.5}` |
| `dict[str, Any]` | 接入结构未知的数据 | `Any` 跳过检查；`object` 也能接收任意值，但做特定操作前须缩小类型范围 |
| `int \| str` | 限定几种允许的类型 | 旧写法 `Union[int, str]`；运行时可用 `isinstance(x, int \| str)` |
| `dict[str, Any] \| None` | 查不到商品时返回 `None` | `X \| None` 等价于 `Optional[X]`，不是 Java 的包装对象，也不等于参数可省略 |
| `if item is not None:` | 缩小联合类型，保留合法假值 | `0`、`{}` 不是缺失；`is` 不调用可重载的 `__eq__` |
| `Callable[[float], float]` | 注入折扣策略，类似 `Function<Double, Double>` | 接受签名匹配的函数、lambda、带 `__call__` 的实例或 `functools.partial` |
| `Callable[[], None]` | 声明无参回调 | 内层列参数，如 `Callable[[int, str], bool]`；`Callable[..., int]` 只约束返回类型 |
| `price.__annotations__` | 查看函数注解 | `return` 项是声明的返回类型 |

## 速查：怎样选类型，怎样处理失败

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `class Named(Protocol):` | 按属性或方法签名约束对象 | 声明 `name: str` 或要求 `render(self) -> str`；第三方类无须继承协议 |
| `@runtime_checkable` | 允许 `isinstance(obj, Named)` | 不加会抛 `TypeError`；加了也只探测成员是否存在，不查类型和方法签名 |
| `T = TypeVar("T")` | 让输入与输出共享类型参数 | `list[T]` 取首项返回 `T \| None`，传 `list[str]` 可推断为 `str \| None` |
| `class Page(Generic[T]):` | 声明泛型分页类 | 只给普通类写 `items: list[T]` 不会让它支持 `Page[str]` |
| `class Order(TypedDict):` | 按键指定值类型 | mypy 能发现 `order["qyt"]`；运行时仍是 `dict`，不校验 `json.loads()` 的结果 |
| `note: NotRequired[str]` | 允许缺键 | `note: str \| None` 仍要求有键；`class Patch(TypedDict, total=False):` 默认各键可省 |
| `except (KeyError, TypeError, ValueError):` | EAFP：先尝试再处理失败 | 对应缺键、对 `None` 取下标、`float("abc")`；裸 `except:` 会吞掉用户中断 |
| `if key in data:` | LBYL：先判断再操作 | 若只需默认值，用 `data.get(key, default)`；已有值为 `None` 时不替换 |
| `uv run --extra dev mypy 01_python_core/ch07/ch07_assignment.py` | 提交前做静态检查 | 仓库启用 `strict`，缺函数注解、裸 `list` / `dict`、参数错都会报错 |
| `import this` | 查看 The Zen of Python | 明确、简单、扁平、可读；EAFP 是惯例，不是原句 |

## 经典写法：让第三方类满足 Protocol

通讯录只需要名字。由消费方定义最小协议，静态检查器按结构匹配，无须让各团队的类都 `implements` 同一个 Java 接口。

```python
from typing import Protocol, runtime_checkable

@runtime_checkable
class Named(Protocol):
    name: str

class Shop:
    name = "旗舰店"

class LegacyShop:
    name = 42

def label(shop: Named) -> str:
    return shop.name.strip()

print(label(Shop()))  # 旗舰店
print(isinstance(LegacyShop(), Named), isinstance(object(), Named))  # True False
```

`LegacyShop` 有 `name`，但整数不能 `.strip()`。即使 `isinstance` 为真，直接写 `label(LegacyShop())` 也会被 mypy 拦下。

## 经典写法：让分页和取首项共享类型

`TypeVar` 对应 Java 的 `<T>`。若取首项只返回 `object`，即使排除 `None`，检查器也不知道它能否调用 `.upper()`。

![先排除 None，再调用字符串方法；空列表和首项为 0 是两种结果。](../../web/assets/diagrams/ch07.svg)

```python
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")

def first(items: list[T]) -> T | None:
    return items[0] if items else None

@dataclass
class Page(Generic[T]):
    items: list[T]
    total: int
    page: int = 1

    def page_count(self, size: int) -> int:
        if size <= 0:
            raise ValueError("每页条数必须为正")
        return -(-self.total // size)

page = Page[str](["kb-01", "ms-02"], total=7)
sku = first(page.items)
print(sku.upper() if sku is not None else "空页", page.page_count(2))  # KB-01 4
print(first([0]), first([]))  # 0 None
```

`//` 向下取整，两次取负即向上取整。页数看 `total`，不是当页长度。`Page[str]` 不做运行时逐项检查。原题的类工厂返回类本身（`return Page`）。

## 例题：营销配置异常时仍能生成对账单

给定已校验的订单列表和外部配置，按顺序输出 `订单号: ¥金额`，保留两位小数。`promo.rate` 是减免比例，接受数字或数字字符串；缺失、空值、布尔值、解析失败或超出 `[0, 1]` 时按原价。

只对配置解析容错，用 `Callable` 注入计价策略。这样订单字段写错不会被误当成“没有优惠”。

```python
from typing import Any, Callable, TypedDict

class Order(TypedDict):
    id: str
    qty: int
    unit_price: float

def discount_rate(config: dict[str, Any]) -> float:
    try:
        raw = config["promo"]["rate"]
        if isinstance(raw, bool):  # float(True) 是 1.0，会误免整单
            return 0.0
        rate = float(raw)
    except (KeyError, TypeError, ValueError, OverflowError):
        return 0.0
    return rate if 0 <= rate <= 1 else 0.0

def reconcile(orders: list[Order], strategy: Callable[[float], float]) -> list[str]:
    rows = []
    for order in orders:
        base = round(order["qty"] * order["unit_price"], 2)
        due = round(strategy(base), 2)
        rows.append(f"{order['id']}: ¥{due:.2f}")
    return rows

orders: list[Order] = [{"id": "A001", "qty": 2, "unit_price": 59.5}]
configs: list[dict[str, Any]] = [{"promo": {"rate": "0.1"}}, {"promo": None}]
for config in configs:
    rate = discount_rate(config)
    print(reconcile(orders, lambda amount: amount * (1 - rate)))
```

`2 × 59.50` 减免 10% 后打印 `['A001: ¥107.10']`；`promo` 为空则打印 `['A001: ¥119.00']`。原题用 `float`，实际清算宜用整数分或 `Decimal` 并约定舍入规则。外部订单可先用 Ch14 的 Pydantic 校验。

> **Python 思路**：直接取值省一次查找，也避免了先查再取时键在中途被删的问题，但不保证整段操作原子。偶发失败用小范围 `try`，坏数据占多数时先判断再处理。

## 自测

**选做**：给 `Order` 加上可缺省的 `max_discount`，表示每行最多减免多少元。仍用上面的 `A001` 和 `"0.1"`，上限为 `5.0`、`0.0`、缺键时应分别得到 `¥114.00`、`¥119.00`、`¥107.10`。不能用真值判断把零上限当成缺省。

原题均为选练，推荐 `make_named_protocol`（§7.4）、`make_page_class`（§7.6）、`build_reconciliation_rows`（§7.9）。[原作业](./ch07_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
