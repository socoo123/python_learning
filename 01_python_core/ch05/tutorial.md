# Ch05 · OOP：类、dataclass、property、继承与魔术方法

收银台有两行明细：键盘两件、鼠标一件。`len(cart)` 该返回 2 还是 3？如果再加一件，谁负责更新总价？把这些规则放在类里，报表和结算接口就不用各算一遍。

Python 用 `dataclass` 描述数据，用 `property` 暴露派生值。要让对象像内置容器一样支持 `len`、`in` 和 `for`，不用像 Java 那样声明 `implements`，在类上实现对应的双下划线方法（dunder）即可。这就是按行为识别对象的“鸭子类型”。

## 速查：建模、属性与继承

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `class Product:` | 定义类，直接调用类来创建实例 | `Product("键盘", 599)`，不写 `new` |
| `__new__(cls, ...)` | 创建并返回实例 | 通常沿用基类实现，定制不可变类型时才常用 |
| `__init__(self, name, price)` | 初始化已创建的实例 | `self.name = name`；调用时自动传入 `self`，不是手动传 `this` |
| `def add(self, sku, qty=1):` | 用默认参数表达可选入参 | `c.add("A")` 等价于 `c.add("A", 1)`；同名方法后定义覆盖前定义，不按签名重载 |
| `return Product` | 工厂返回类本身，供调用方实例化 | 函数内也能定义类；`collections.namedtuple("Point", "x y")` 也返回类 |
| `@dataclass` | 按标注字段生成 `__init__`、`__repr__`、`__eq__` | 如 `name: str` 排在 `stock: int = 0` 前；普通位置字段先必填后默认，默认可改 |
| `field(default_factory=list)` | 为每个数据类实例新建列表 | `items: list = field(default_factory=list)`；从 `dataclasses` 导入 |
| `@dataclass(frozen=True)` | 像 Java record 一样禁止重新赋值 | 不会冻结字段内部的列表；默认判等规则下会生成哈希方法 |
| `@property` | 将计算方法作为属性读取 | `o.total` 每次调用 getter；`o.total()` 会尝试调用结果值 |
| `@price.setter` | 为已有属性加赋值校验 | 未定义 setter 时，给只读属性赋值抛 `AttributeError` |
| `class SaleCart(Cart):` | 继承并按同名覆盖行为 | 不重写就继承；若重写初始化，需显式调用 `super().__init__()` 才会执行上层初始化 |
| `super().total` | 复用查找顺序中下一处 `total` 实现 | 父类是属性就不加括号；写 `self.total` 会递归调用自己 |
| `Receipt.__mro__` | 查看多继承的方法查找顺序（MRO） | `class Receipt(AuditMixin, Cart):` 在两个基类都直接继承 `object` 时如下图 |

![在 Receipt 的查找顺序中，AuditMixin 里的 super() 从 Cart 继续查找，而不是直接跳到 object。](../../web/assets/diagrams/ch05.svg)

Python 用 C3 算法把继承关系排成一条查找链。若 `AuditMixin` 里调用 `super()`，在这个例子中会继续查 `Cart`。多继承适合小型行为扩展（Mixin）；折扣策略若经常组合、替换，优先把策略作为参数传给购物车，而非为每种组合建子类。

## 速查：容器、运算符与显示协议

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `__len__(self)` | 定义 `len(c)` 的业务口径 | 必须返回非负整数；库存按 SKU 种数，结算按件数 |
| `__bool__(self)` | 定义 `if c:` 的真假 | 未实现时看 `__len__`，长度 0 为假；两者都没有则为真 |
| `__contains__(self, sku)` | 实现 `sku in c` | 委托字典查键平均 O(1)；未实现时先尝试迭代查找，再尝试从 0 开始按序索引 |
| `__iter__(self)` | 让 `for`、`list(c)` 能遍历 | 返回迭代器，如 `iter(self._stock)`，不要直接返回字典 |
| `__next__(self)` | 让迭代器支持 `next(it)` | 耗尽时抛 `StopIteration`；容器借用内置迭代器就不用自己写 |
| `__getitem__(self, key)` | 支持 `prices[sku]` 或序列索引 | 字典缺键抛 `KeyError`；序列越界抛 `IndexError`，`c[1:3]` 传入 `slice` 对象 |
| `__add__(self, other)` | 为 `a + b` 定义加法 | 金额、合单应返回新对象；不支持的类型返回 `NotImplemented` |
| `__radd__(self, other)` | 让右操作数也有机会处理加法 | 两边均不支持时 `+` 抛 `TypeError`；`NotImplemented` 是返回值，不是异常 |
| `__eq__(self, other)` | 定义 `a == b` 的值相等规则 | 不认识的类型返回 `NotImplemented`；双方都不处理时按身份比较，而非抛异常 |
| `__hash__(self)` | 支持 `hash(a)`、集合去重、字典键 | 相等对象哈希必须相同，如按金额判等就用 `hash(self.amount)`；入表后值不能变 |
| `__repr__(self)` | 为 `repr(a)` 和调试回显提供明确表示 | `f"Money({self.amount:.2f})"` → `Money(12.50)` |
| `__str__(self)` | 为 `str(a)` 和 `print(a)` 提供用户文案 | 没有自定义时，默认实现会使用 `__repr__` |

## 经典写法：把库存快照当字典查

仓库发来的字典会继续更新，但本次盘点要保留接收时的数据。库存数是整数，浅拷贝外层字典就够了。零库存和没有登记是两种状态，不能用取值的真假判断 SKU 是否存在。

```python
class Inventory:
    def __init__(self, stock):
        self._stock = dict(stock)

    def __len__(self):
        return len(self._stock)

    def __contains__(self, sku):
        return sku in self._stock

    def __iter__(self):
        return iter(self._stock)

    def __getitem__(self, sku):
        return self._stock[sku]

stock = {"KB": 0, "MS": 3}
inv = Inventory(stock)
stock["KB"] = 8
print(len(inv), list(inv))            # 2 ['KB', 'MS']，按插入顺序
print("KB" in inv, inv["KB"])        # True 0
```

## 经典写法：金额既能相加，也能当字典键

Java 的 `equals` 和 `hashCode` 要配套。Python 普通类只写 `__eq__` 不写 `__hash__`，后者会变成 `None`，用作键时报 `TypeError`。默认可变的 `dataclass` 也如此。这里用冻结的数据类，让它按同类型、同字段判等并生成哈希；别用 `unsafe_hash=True` 掩盖键会变的问题。

```python
from dataclasses import dataclass
from decimal import Decimal

@dataclass(frozen=True)
class Money:
    amount: Decimal

    def __add__(self, other):
        if not isinstance(other, Money):
            return NotImplemented
        return Money(self.amount + other.amount)

    def __repr__(self):
        return f"Money({self.amount:.2f})"

a, b = Money(Decimal("0.10")), Money(Decimal("0.20"))
ledger = {a + b: "已入账"}
print(a, a + b, ledger[Money(Decimal("0.30"))])  # Money(0.10) Money(0.30) 已入账
```

`Decimal` 从十进制字符串构造，避开二进制浮点误差。`:.2f` 只改变显示，不会替业务决定何时舍入。

## 例题：两行三件，整单打九折

输入是商品编码、单价（整数分）、数量（正整数，默认 1）。键盘单价 199 分买两件，鼠标单价 107 分买一件。要求能遍历明细，`len(cart)` 返回 **3 件**，小票显示 **2 行**。普通车合计 505 分；折扣车整单九折，454.5 分按半分进一得到 **455 分**。另一辆空车必须仍为 0。

父类只维护明细，金额读取时现算。子类继承加购、计件和小票，只替换金额规则。非负整数按百分比计算时，先加 50 再整除 100 就能按半分进一。

```python
class Cart:
    def __init__(self):
        self._items = []

    def add(self, sku, price, qty=1):
        self._items.append((sku, price, qty))

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return sum(qty for _, _, qty in self)

    @property
    def total(self):
        return sum(price * qty for _, price, qty in self)

    def __repr__(self):
        return f"{len(self._items)} 行，{len(self)} 件，{self.total} 分"

class SaleCart(Cart):
    def __init__(self, pay_percent=90):
        super().__init__()
        self.pay_percent = pay_percent

    @property
    def total(self):
        return (super().total * self.pay_percent + 50) // 100

for cart in (Cart(), SaleCart()):
    cart.add("KB", 199, 2)
    cart.add("MS", 107)
    print(cart)          # 依次为 2 行，3 件，505 分 和 2 行，3 件，455 分
print(SaleCart())        # 0 行，0 件，0 分
```

> **Python 思路**：不要在类体写 `_items = []`，那会让所有车共享同一个列表。每辆车只存自己的明细，`__repr__` 再复用 `len(self)` 和 `self.total`。这样不会漏更新总价，代价是每次计件、求和都要扫描明细。

## 自测

**选做 Lab：合并两张折扣单。** 给 `SaleCart` 增加 `__add__`。两辆九折车各买 1 件 5 分的商品，合并后应为 `2 行，2 件，9 分`，原车各仍为 `1 行，1 件，5 分`。合单后再加商品不能改动原车；不同折扣率拒绝合并，抛 `ValueError`。为什么不能直接相加两个 `total`？

原题均为选练：`make_money_class`（§5.4）、`make_discount_cart_class`（§5.5）、`make_checkout_class`（§5.6）。作业要求在函数里定义并返回类，不是实例。

[原作业](./ch05_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
