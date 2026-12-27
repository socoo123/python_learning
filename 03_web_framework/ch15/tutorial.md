# Ch15 · FastAPI 路由参数：路径、查询、嵌套请求体与分页排序

商城加了商品搜索，为什么 `GET /products/search?q=键盘` 却报「商品 ID 不是整数」？FastAPI **先按注册顺序匹配路由，再转换和校验参数**。若同为 GET 的 `/products/{product_id}` 注册在前，它会接住 `search`，转换失败就返回 422，不会回头找另一条路由。

因此先注册 `/products/search`、`/products/ranking`，最后注册动态详情路由。与 Spring 显式写 `@PathVariable`、`@RequestParam`、`@RequestBody` 不同，FastAPI 默认看占位符名称和类型注解；同一份函数签名还会生成 OpenAPI 文档。

## 速查：路径、查询与列表处理

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `product_id: int = Path(ge=1)` | 提取同名 `{product_id}`，路径参数必填 | `/products/abc` 转换失败、`/products/0` 越界，均为 422 |
| `category: str \| None = None` | 不在路径里的普通标量默认取自查询串 | `\| None` 表示可空，`= None` 才让调用方能省略它 |
| `if max_price is not None:` | 只应用传入的筛选条件 | 类目精确相等、价格上下限含端点，可叠加；`0`、`False`、`""` 都不等于未传 |
| `q: str = Query(min_length=2)` | 声明必填关键词 | 缺失或 `q=机` → 422；`q=键盘` 合法 |
| `q in p.name or q in p.category` | 搜索名称或类目中的子串 | `影音` 能匹配类目「影音设备」下的耳机 |
| `limit: int = Query(10, ge=1, le=50)` | 限制搜索结果数量 | 默认 10，范围 1～50；先匹配再取 `matched[:limit]` |
| `sort_by: Literal["price", "stock"] = "price"` | 用 `typing.Literal` 限定排序字段，`/docs` 显示枚举 | `sort_by=name` → 422；方向同理用 `Literal["asc", "desc"]` |
| `sorted(rows, key=lambda p: getattr(p, sort_by), reverse=order == "desc")` | 按对象属性排序，返回新列表 | 字段先过白名单；字典用 `p[sort_by]`，不要把原始输入拼进 SQL |
| `page: int = Query(1, ge=1)` | 从第 1 页计数 | `page=0` → 422；`start = (page - 1) * size` |
| `size: int = Query(10, ge=1, le=100)` | 限制单页条数 | 取 `rows[start:start + size]`，切片右端不含，越界得 `[]` |
| `(total + size - 1) // size` | 用整数除法向上取整，算总页数 | `total` 是筛选后、切片前的条数；每页 10 条时，12 条共 2 页，0 条共 0 页 |

## 速查：请求体、文件表单与路由分组

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `order: OrderCreate` | 单个 Pydantic 模型默认从 JSON 请求体读取 | `application/json`，函数内用 `order.customer` 访问字段 |
| `items: list[Line] = Field(min_length=1)` | 至少一行，逐行递归校验模型 | `items=[]` 或任一行不合法，整单 422 |
| `quantity: int = Field(gt=0, le=99)` | 校验模型字段；`Path`、`Query` 也用同一套约束 | `gt/lt` 不含端点，`ge/le` 含端点；字符串可用 `min_length`、`pattern` |
| `raise HTTPException(404, "商品不存在")` | 中断请求并返回错误详情 | ID 合法但查无商品 → 404，不要返回 `None`；本章库存不足 → 400 |
| `username: str = Form()` | 读取登录表单字段 | 普通表单为 `application/x-www-form-urlencoded`，客户端传 `data={"username": "li"}` |
| `file: UploadFile = File()` | 接收 `multipart/form-data` 上传 | 可同时收 `Form()` 字段，不能再把整个请求体当 JSON；需 `--extra web` 中的 `python-multipart` |
| `await file.read(65536)` | 在异步端点分块读上传内容 | 每次最多 64 KiB，读到 `b""` 结束；不传大小会一次读完剩余内容 |
| `router = APIRouter(tags=["商品"])` | 像拆 Controller 一样按资源组织端点 | 用 `@router.get("/search")` 挂载，`tags` 控制文档分组 |
| `app.include_router(router, prefix="/products")` | 注册整组路由，统一添加前缀 | 上例成为 `/products/search`；可换前缀复用，也可传 `tags` 或 `dependencies=[Depends(check)]` 统一鉴权 |

## 经典写法：嵌套订单先验形状，再查库存

不必像 Java Bean Validation 那样逐层标 `@Valid`。下面用 `TestClient` 在进程内发请求，不启动服务器。报价只读库存：同一商品拆成两行也要合并数量，否则每行都通过，合计却超卖。

```python
from collections import Counter
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

class Line(BaseModel):
    product_id: int = Field(ge=1)
    quantity: int = Field(gt=0, le=99)

class OrderCreate(BaseModel):
    customer: str = Field(min_length=1)
    items: list[Line] = Field(min_length=1)

app = FastAPI()
stock = {1: 3}

@app.post("/quote")
def quote(order: OrderCreate):
    needed = Counter()
    for line in order.items:
        needed[line.product_id] += line.quantity
    for pid, qty in needed.items():
        if pid not in stock:
            raise HTTPException(404, "商品不存在")
        if qty > stock[pid]:
            raise HTTPException(400, "库存不足")
    return {"units": sum(needed.values())}

with TestClient(app) as client:
    for pid, quantities in [(1, [1, 2]), (1, [2, 2]), (9, [1]), (1, [0])]:
        items = [{"product_id": pid, "quantity": n} for n in quantities]
        r = client.post("/quote", json={"customer": "李四", "items": items})
        print(r.status_code, r.json()["units"] if r.is_success else "拒绝")
```

依次是 `200 3`、`400 拒绝`、`404 拒绝`、`422 拒绝`。最后一次根本没进入函数。正式下单还要保存商品名和单价快照，按单价乘数量算小计、求和得总额，分配订单 ID，成功创建后返回 201。报价不等于锁定库存。

## 例题：免费商品能否单独上榜？

给定四件商品，`GET /products/ranking` 按价格上限筛选，再按价格或库存排名，每页默认 2 条。返回本页 ID 和分页信息。同价维持原有 ID 升序。上限 100 时，按价格升序应是 `2、3、4`，第 2 页只剩 `[4]`，第 3 页为空但总数仍是 3。上限为 0 应只剩 `[2]`。

![对筛选结果排序、计数，再截取页面。第 2 页只有 ID 4，总数仍然是 3。](../../web/assets/diagrams/ch15.svg)

```python
from typing import Literal
from fastapi import APIRouter, FastAPI, Query
from fastapi.testclient import TestClient

products = [
    {"id": 1, "price": 199, "stock": 3}, {"id": 2, "price": 0, "stock": 5},
    {"id": 3, "price": 89, "stock": 2}, {"id": 4, "price": 89, "stock": 6},
]
router = APIRouter(tags=["商品"])

@router.get("/ranking")
def ranking(
    max_price: int | None = None,
    sort_by: Literal["price", "stock"] = "price",
    order: Literal["asc", "desc"] = "asc",
    page: int = Query(1, ge=1),
    size: int = Query(2, ge=1, le=100),
):
    matches = (p for p in products if max_price is None or p["price"] <= max_price)
    rows = sorted(matches, key=lambda p: p[sort_by], reverse=order == "desc")
    total, start = len(rows), (page - 1) * size
    return {"items": [p["id"] for p in rows[start:start + size]],
            "page": page, "size": size, "total": total, "pages": (total + size - 1) // size}

app = FastAPI()
app.include_router(router, prefix="/products")
with TestClient(app) as client:
    for query in ["max_price=100&page=2", "max_price=100&page=3", "max_price=0",
                  "sort_by=stock&order=desc", "sort_by=name"]:
        r = client.get("/products/ranking?" + query)
        print(query, r.status_code, r.json() if r.is_success else "非法参数")
```

> **Python 思路**：`matches` 是生成器，逐个交给 `sorted`，无需先建筛选列表。Python 排序稳定，同价时保留输入顺序。库存降序首页是 `[4, 2]`，非法字段返回 422。接数据库后要显式加唯一的次排序键，如 `ORDER BY price, id`，再用 `OFFSET/LIMIT`；`COUNT(*)` 复用相同筛选条件。

## 自测

**选做**：给榜单加可选的 `min_stock`，非负、含下限。`?min_stock=5&size=1&page=2` 应得 `items=[4]`、`total=2`、`pages=2`；`?min_stock=-1` 应返回 422。

[原作业](./ch15_assignment.py)（均为选练）：`search_products`（§15.3）、`list_orders`（§15.4）、`create_order`（§15.6）。[展开原讲义](./full.md) · [复习卡](./review.md)
