# Ch19 · 数据库 ORM：SQLAlchemy 2.0

商城扣了库存，写订单时却撞上重复单号，谁把库存补回来？用数据库事务把两次写入绑在一起，第二步失败就整体回滚。至于两个请求同时抢最后一件商品，还得看扣库存的 SQL 怎么写。

SQLAlchemy 的 **Core** 提供连接管理和 SQL 表达式；**ORM** 在其上把表映射为 Python 类，像 Hibernate 一样跟踪对象变化。常规 CRUD 用对象，抢库存用带条件的 `UPDATE`，两者能用同一个会话。以下示例使用 `web` 依赖组中的 SQLAlchemy 2.0 和内存 SQLite，分别运行即可。

## 速查：连接、会话与建模

`Engine` 类似 `DataSource`，`SessionLocal` 是工厂，两者可全局复用。`Session` 类似 `EntityManager`，记着加载过的对象和未提交的改动。每个请求新建一个，不能让并发请求互相提交对方的改动。

| 写法 | 解决什么问题 | 例子或边界 |
| --- | --- | --- |
| `create_engine("sqlite:///:memory:")` | 配置数据库方言、驱动和连接池 | 内存库随连接消失；调试可加 `echo=True` 看 SQL |
| `create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})` | FastAPI 跨线程测试共享同一内存库 | 前者复用单连接，后者解除线程检查；不保证并发写安全 |
| `SessionLocal = sessionmaker(bind=engine)` | 创建会话工厂 | `autoflush=False` 停止查询前自动刷写；`expire_on_commit=False` 让已加载属性在提交后不过期 |
| `db: Session = Depends(get_db)` | 注入请求级会话 | `get_db` 中用 `with SessionLocal() as db:` 包住 `yield db`，退出即关闭，不自动提交 |
| `class Base(DeclarativeBase)` | 收集模型的表定义 | 子类用 `__tablename__ = "orders"` 指定表名 |
| `id: Mapped[int] = mapped_column(primary_key=True)` | 声明类型和主键 | SQLite 单列整数主键可自动生成；`name: Mapped[str]` 可直接推断非空字符串列 |
| `mapped_column(unique=True, index=True)` | 为邮箱建唯一索引 | 普通检索列只设 `index=True`；`mapped_column(default="created")` 指定插入默认值 |
| `mapped_column(ForeignKey("users.id"))` | 声明订单上的 `user_id` 外键列 | `product_id` 同理指向 `products.id`；SQLite 要启用 `PRAGMA foreign_keys=ON` 才能依赖外键检查 |
| `relationship(back_populates="orders")` | 从订单导航到用户，不建列 | `Order.user` 对应 `User.orders: Mapped[list["Order"]]`，另一侧填 `back_populates="user"` |
| `relationship(secondary=product_tags)` | 表达商品与标签的多对多 | 关联表存两端外键；订单还有数量、成交价，应单独建模 |

## 速查：查询、写入与关系加载

| 写法 | 解决什么问题 | 例子或边界 |
| --- | --- | --- |
| `db.get(Product, 3)` | 按主键找对象 | 优先复用会话中的未过期对象；不存在返回 `None`，详情接口转 404 |
| `stmt = select(Product).where(Product.category == category)` | 按类目过滤 | 类属性的 `==` 构造绑定参数的 SQL 条件，不用 f-string 拼输入；多次 `where` 按 AND 合并 |
| `stmt.order_by(Product.id).offset((page - 1) * size).limit(size)` | 确定顺序后分页 | 页码从 1 起；第 2 页每页 2 条跳过 2 条，越界得空列表 |
| `db.execute(stmt).scalars().all()` | 执行语句，取每行第一项，收集成列表 | 单实体查询可简写为 `db.scalars(stmt).all()` |
| `db.execute(stmt).scalar_one_or_none()` | 查唯一邮箱 | `select(User).where(User.email == email)` → 用户或 `None`；多行抛异常 |
| `db.add(p)` | 登记待插入对象 | 此时还没发 INSERT；批量用 `db.add_all([a, b])` |
| `db.flush()` | 把待办 SQL 发到当前事务 | 通常已能读到自增 `p.id`，仍可回滚 |
| `p.price = 99` | 修改会话托管的对象 | 脏检查在刷写时生成 UPDATE；删除用 `db.delete(p)` 标记 |
| `db.commit()` | 刷写并提交事务 | 即使关闭自动刷写也会先 flush；需要重读数据库值时再 `db.refresh(p)` |
| `with SessionLocal.begin() as db:` | 同时管理会话与事务 | 正常退出提交，异常向外传播则回滚，最后关闭；手动管理时刷写失败须先 `db.rollback()` 才能复用 |
| `select(Order, Product).join(Order.product)` | 一条 SQL 查订单和商品 | 也可 `.join(Product, Order.product_id == Product.id)`；按 `for o, p in db.execute(stmt)` 解包，别用 `.scalars()` 丢掉商品 |
| `select(Order).options(selectinload(Order.product))` | 批量预加载关联对象 | 先查订单，再用 `IN` 分批查商品；要继续访问 `o.product` 时用 |

**N+1 怎么数？** 一次查出 100 单，若商品各不相同且会话里都没有，循环读 `o.product.name` 可能再查 100 次。只展示商品名可直接联查；裸 `join` 只决定如何连接表，不等于已经填好 `o.product`。查用户订单时先区分用户不存在（404）和用户存在但无订单（`[]`）。

## 经典写法：给商品查询逐项加条件

不同于拼 JPQL 字符串，`select()` 返回可组合的语句。下面筛出价格在 80 到 100 元的书，按价格升序取第 2 页，每页 1 本。先命中 89 元的《Python》和 99 元的《重构》，所以打印 `['重构']`。

```python
from sqlalchemy import create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

class Base(DeclarativeBase):
    pass

class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    price: Mapped[int]

engine = create_engine("sqlite:///:memory:")
Base.metadata.create_all(engine)
with Session(engine) as db:
    books = [("重构", 99), ("设计模式", 75), ("Python", 89)]
    db.add_all([Product(name=n, price=p) for n, p in books])
    db.commit()
    low, high, page, size = 80, 100, 2, 1
    stmt = select(Product)
    if low is not None:
        stmt = stmt.where(Product.price >= low)
    if high is not None:
        stmt = stmt.where(Product.price <= high)
    stmt = stmt.order_by(Product.price, Product.id).offset((page - 1) * size).limit(size)
    print([p.name for p in db.scalars(stmt)])
```

> **Python 思路**：`if high:` 会把合法的上限 `0` 当成没传，应用 `is not None`。`where()` 返回新语句，要接住返回值。价格相同再按主键排序，分页才有确定的先后。

## 例题：扣完库存才发现单号重复

**输入与要求**：商品 1「键盘」库存 3，用户和商品已校验。按顺序处理 `(单号, 数量)`：`A 买 2`、`A 买 1`、`B 买 2`。数量必须为正；不得超卖，写单失败也不能少货。预期依次打印「成功、写单失败、库存不足」，最终库存 `1`，订单明细只有 `[('A', '键盘', 2)]`。

**思路**：只把两步放进同一个事务，还不能避免两个请求先后读到相同的旧库存。把 `stock >= qty` 写进 UPDATE 的条件，让数据库在扣减时判断。单号设为主键，第二次 A 会先扣掉最后一件，再因插入冲突回滚。

![按条件扣库存后，只有更新一行才写单；第二次写入单号 A 失败，事务回滚把库存从 0 恢复到 1。](../../web/assets/diagrams/ch19.svg)

```python
from sqlalchemy import ForeignKey, create_engine, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

class Base(DeclarativeBase):
    pass

class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    stock: Mapped[int]

class Order(Base):
    __tablename__ = "orders"
    code: Mapped[str] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    quantity: Mapped[int]
    product: Mapped[Product] = relationship()

engine = create_engine("sqlite:///:memory:")
Base.metadata.create_all(engine)
SessionLocal = sessionmaker(bind=engine)
with SessionLocal.begin() as db:
    db.add(Product(id=1, name="键盘", stock=3))

def buy(code, qty):
    if qty <= 0:
        return "数量无效"
    with SessionLocal.begin() as db:
        take = (update(Product)
                .where(Product.id == 1, Product.stock >= qty)
                .values(stock=Product.stock - qty))
        if db.execute(take).rowcount == 0:
            return "库存不足"
        db.add(Order(code=code, product_id=1, quantity=qty))
    return "成功"

for code, qty in [("A", 2), ("A", 1), ("B", 2)]:
    try:
        print(buy(code, qty))
    except IntegrityError:
        print("写单失败")

with SessionLocal() as db:
    stmt = select(Order, Product).join(Order.product).order_by(Order.code)
    print(db.get(Product, 1).stock)
    print([(o.code, p.name, o.quantity) for o, p in db.execute(stmt)])
```

在 `with` **外**捕获异常，因为退出时才可能刷写 INSERT 并报错。最后另开会话查两张表，核对的不是刚改过的 Python 对象。注册邮箱同理：先查不能消除并发竞态，要用唯一约束兜底，确认是邮箱冲突才转 409。

## 速查：测试隔离、异步与迁移

| 写法 | 解决什么问题 | 例子或边界 |
| --- | --- | --- |
| `Base.metadata.create_all(engine)` | 按模型创建缺失的表 | 测试可用 `@pytest.fixture(autouse=True)` 每例建表，`yield` 后 `Base.metadata.drop_all(engine)`；仅限隔离库，不会自动给旧表加列 |
| `create_async_engine(url)` | 配合异步驱动和 `AsyncSession` | `async def` 中 `await db.execute(stmt)`；同步 `Session` 配 FastAPI 的 `def` 端点，由线程池执行 |
| `alembic init migrations` | 初始化版本化迁移，类似 Flyway | 配置目标库，导入全部模型并设置 `target_metadata = Base.metadata` |
| `alembic revision --autogenerate -m "add orders"` | 比对模型与数据库，生成迁移草案 | 先审阅 `upgrade()` 和 `downgrade()`；改列名可能被识别为删列再新增 |
| `alembic upgrade head` | 将数据库升级到最新版本 | 用 `alembic current` 检查版本；上线前在有旧数据的库验证迁移 |

## 自测

**选做 Lab**：把例题请求换成 `[("A", 2), ("A", 1), ("B", 0), ("C", 1)]`。预期依次为成功、写单失败、数量无效、成功；库存 `0`，明细 `[('A', '键盘', 2), ('C', '键盘', 1)]`。若把扣库存单独提交，哪一笔会由成功变为库存不足？

原题均为选练，推荐 `list_products`（§19.5）、`place_order`、`list_user_orders`（§19.7）。[原作业](./ch19_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
