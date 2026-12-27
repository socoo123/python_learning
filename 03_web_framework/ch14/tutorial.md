# Ch14 · FastAPI 入门：第一个商品 API 与 Pydantic v2 模型

运营把售价填成字符串 `"599"`，接口该不该收？返回仓库记录会不会泄露成本价？用 FastAPI 写 HTTP API，可以分别声明**客户端能写什么、能读什么**。

普通 Python 函数不强制检查类型。FastAPI 读取函数签名，借助 Pydantic 解析、校验、序列化，再据此生成 OpenAPI，分别对应 Spring 参数绑定、Bean Validation、Jackson 和 springdoc。

![PUT 先校验参数，再查商品：参数错误返回 422，商品不存在返回 404，替换成功后按 Public 模型返回 200。](../../web/assets/diagrams/ch14.svg)

## 速查：Pydantic v2 请求模型

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `class ProductCreate(BaseModel):` | 定义带校验的 DTO | 端点参数 `p: ProductCreate` 默认绑定 JSON 请求体 |
| `Field(min_length=1, max_length=50)` | 限制名称长度 | 拒绝空串，纯空格仍能通过，不等于 `@NotBlank` |
| `Field(gt=0, description="售价")` | 正价约束与文档说明 | `price: float = 0` 只设默认值，挡不住负数 |
| `Field(default=0, ge=0)` | 库存非负 | 省略得 0；`null` 不符合 `int` |
| `Field(pattern=r"^[A-Z]{2}-\d{3}$")` | 校验 SKU 格式 | 接受 `KB-001`，拒绝 `kb-001` |
| `Field(gt=0, strict=True)` | 拒绝字符串售价 | 默认 `float` 接受 `"599"`，拒绝 `"abc"`；严格模式都拒绝 |
| `ProductCreate.model_validate(raw)` | 从字典校验建模 | 失败抛 `ValidationError`；FastAPI 请求校验失败回 422 |
| `p.model_dump()` | 模型转字典 | v2 替代 `p.dict()`；包含默认值 |
| `p.model_copy()` | 复制模型 | 默认浅拷贝；嵌套可变对象用 `deep=True` |

## 经典写法：用关键字解包补上服务端 ID

创建和替换共用一张入库单，区别是 ID 来自发号器还是路径。不用写五个 setter，`**` 会把字典各项展开成同名关键字参数。

```python
from pydantic import BaseModel, Field

class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    category: str = Field(min_length=1)
    price: float = Field(gt=0)
    stock: int = Field(default=0, ge=0)
    sku: str = Field(pattern=r"^[A-Z]{2}-\d{3}$")

class Product(ProductCreate):
    id: int

p = ProductCreate(name="键盘", category="外设", price="599", sku="KB-001")
product = Product(id=5, **p.model_dump())
print(product.id, product.price, product.stock)  # 5 599.0 0
```

> **Python 思路**：展开 `p.model_dump()` 而非原始请求。入库单没有 `id`，Pydantic 默认忽略它；想拒收多余字段，在模型中设置 `model_config = ConfigDict(extra="forbid")`（从 `pydantic` 导入）。

## 速查：FastAPI 路由、状态码与响应

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `app = FastAPI(title="商品 API")` | 创建应用 | `/docs`、`/redoc` 展示 `/openapi.json` 契约 |
| `uv run uvicorn main:app --reload` | 启动开发服务 | 加载 `main.py` 的 `app`；测试无需启动 |
| `@app.get("/products")` | 查询列表，默认 200 | `return list(products.values())` 自动变 JSON 数组；手动 `json.dumps()` 会双重编码 |
| `@app.get("/products/{pid}")` | 按路径查单条 | 同名参数 `pid: int` 把 `7` 转成整数；`abc` 触发 422 |
| `limit: int = 20` | 绑定查询参数 `?limit=3` | 路径中是 `{pid}`，签名误写 `id: int` 会要求查询参数 `id` |
| `@app.post("/products", status_code=201)` | 创建成功 | 不指定默认 200；校验失败不应占用 ID |
| `@app.put("/products/{pid}")` | 全量替换，保留路径 ID | 省略库存重置为 0；部分更新用 PATCH |
| `raise HTTPException(404, detail="商品不存在")` | 资源不存在 | 返回 `{"detail":"商品不存在"}`；`return None` 不会自动变 404 |
| `@app.delete("/products/{pid}", status_code=204)` | 删除成功，无响应体 | 验收 `r.content == b""`，别调 `r.json()` |
| `response_model=list[Product]` | 校验、过滤输出并生成文档 | 逐条剔除未声明的成本价；缺必需字段是服务端错误，不是 422 |
| `TestClient(app)` | 进程内测试，类似 MockMvc | `client.post("/products", json=data)` 发 JSON，用 `r.status_code` 验收 |
| `r.json()["detail"][0]` | 定位 422 的第一处错误 | `loc` 指来源和字段，`type` 是规则名，`msg` 是说明，`input` 是原值 |

## 例题：用 TestClient 验收商品从上架到下架

同款键盘各批次成本均为 80。提交售价 0 应得 422；再提交售价 `"120"`、库存 3，应得 201 和首个 ID 1。改价到 110 时省略库存，回读应为 0。删除应得 204，再查得 404。

所有商品响应都不能暴露 `cost`。让三个端点共用公开模型，核对 HTTP 响应的完整字段。直接调用函数会绕过响应过滤。

```python
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

class Offer(BaseModel):
    price: float = Field(gt=0)
    stock: int = Field(default=0, ge=0)

class Public(Offer):
    id: int

app = FastAPI()
products = {}
_next_id = 1

def lookup(pid: int):
    if pid not in products:
        raise HTTPException(404, detail="商品不存在")
    return products[pid]

@app.post("/products", status_code=201, response_model=Public)
def create(p: Offer):
    global _next_id
    row = {"id": _next_id, "cost": 80, **p.model_dump()}
    products[_next_id] = row
    _next_id += 1
    return row

@app.get("/products/{pid}", response_model=Public)
def get_one(pid: int):
    return lookup(pid)

@app.put("/products/{pid}", response_model=Public)
def replace(pid: int, p: Offer):
    old = lookup(pid)
    products[pid] = {"id": pid, "cost": old["cost"], **p.model_dump()}
    return products[pid]

@app.delete("/products/{pid}", status_code=204)
def delete(pid: int) -> None:
    lookup(pid)
    del products[pid]

with TestClient(app) as client:
    bad = client.post("/products", json={"price": 0})
    err = bad.json()["detail"][0]
    print(bad.status_code, err["loc"], err["type"])  # 422 ['body', 'price'] greater_than
    created = client.post("/products", json={"price": "120", "stock": 3})
    assert created.json() == {"id": 1, "price": 120.0, "stock": 3}
    updated = client.put("/products/1", json={"price": 110})
    current = client.get("/products/1")
    assert updated.json() == current.json() == {"id": 1, "price": 110.0, "stock": 0}
    print(created.status_code, updated.status_code, current.json())
    deleted = client.delete("/products/1")
    print(deleted.status_code, deleted.content, client.get("/products/1").status_code)  # 204 b'' 404
```

`_next_id += 1` 重新绑定名字，漏写 `global` 会触发 `UnboundLocalError`；修改字典内容不需要它。内存发号仅供串行演示。拆分测试时用 `@pytest.fixture(autouse=True)` 逐例重置计数器和商品，避免串数据。

## 自测

**选做：库存报表。** 给 `Offer` 加 `name: str`，实现 `GET /inventory/report`：返回 `total_skus`（记录数）、`total_units`（库存之和）、`total_value`（单价乘库存求和后 `round(..., 2)`）、`out_of_stock`（用 `sorted()` 排序的售罄名称）。录入 A（120 元、3 件）、B（110 元、0 件），应得 `2、3、360.0、["B"]`；删除 A 后应得 `1、0、0.0、["B"]`。

原题均为选练：`build_product_from_create`（§14.2）、`update_product`（§14.6）、`inventory_report`（§14.8）。[原作业](./ch14_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
