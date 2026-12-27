# Ch20 · pytest 测试 API 进阶：TestClient、fixture 与覆盖率

匿名写入单测返回 401，跟在管理员用例后面跑却变成 201？换 `TestClient` 不会重建 FastAPI `app`，鉴权覆盖表和商品字典还是共享的。用 pytest fixture 按需提供资源、还原现场；测鉴权传真实请求头，测商品规则则固定身份。

## 速查：进程内请求与异常（§20.1、§20.5）

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `with TestClient(app) as client:` | 像 MockMvc 一样进程内请求，不开端口 | 基于 httpx；`with` 触发应用启动和关闭 |
| `client.post(url, json=data, headers=h)` | 发 JSON，测真实鉴权 | `h = {"Authorization": f"Bearer {token}"}`；缺头、错用 Basic → 401 |
| `client.get("/products/1")` | 查商品 | 不存在的整数 ID → 404；`GET /products` 查列表 |
| `client.put(url, json=data, headers=h)` | 更新商品 | 测 404 也要给合法请求体和身份，否则可能先报 422 或 401 |
| `client.delete(url, headers=h)` | 删除商品 | 成功 → 204，无正文，不调 `.json()`；再读 → 404 |
| `r.status_code`、`r.json()` | 核对状态码和业务字段 | 创建要同时核对 `201` 和 `r.json()["id"]` |
| `with pytest.raises(HTTPException) as exc:` | 捕获预期异常，类似 `assertThrows` | 退出后查 `exc.value.status_code`；未抛异常则失败 |

## 速查：fixture、依赖覆盖与数据隔离（§20.2、§20.3、§20.6）

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `@pytest.fixture` | 按**参数名**注入，不按类型 | 在测试模块定义或导入；跨文件共享放 `conftest.py` |
| `@pytest.fixture(scope="function")` | 控制资源复用 | 默认逐例；`module` 每模块一次，`session` 每测试进程一次 |
| `PRODUCTS.update({p.id: p for p in SEED_PRODUCTS})` | 装入种子商品 1、2、3 | 若要原地改属性，每次应创建独立模型 |
| `yield list(PRODUCTS.values())` | 暂停并交出数据 | 测试结束后继续执行 `PRODUCTS.clear()`；写在 `return` 后则无效 |
| `app.dependency_overrides[dep] = lambda: "admin"` | 替换 `Depends(dep)`，类似 `@WithMockUser` | 键是原函数对象而非字符串；值是可调用对象 |
| `app.dependency_overrides.clear()` | 清空独占的覆盖表 | 作业由客户端 fixture 在 `yield` 后清理；脚本用 `try/finally` |
| `monkeypatch.setitem(mapping, key, value)` | 只临时改一个键 | pytest 结束该例时恢复旧值，原先没有就删除 |

连真库可按 session 建表、逐例开事务并回滚，覆盖 `get_db` 让应用使用同一事务。另开连接提交则回滚无效，可用 SQLite 内存库或 Testcontainers 临时 PostgreSQL 隔离，必要时逐例 `TRUNCATE` 清表。

## 经典写法：直接测试鉴权函数抛出的异常

作业用非空 token 代表用户名。直接调用依赖查异常原因；走 HTTP 时 FastAPI 把异常转成响应，改查状态码。

```python
import pytest
from fastapi import HTTPException

def get_current_user(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "缺少 Bearer 头")
    token = authorization.removeprefix("Bearer ")
    if not token:
        raise HTTPException(401, "空 token")
    return token

with pytest.raises(HTTPException) as exc:
    get_current_user("Bearer ")
assert exc.value.status_code == 401
print(exc.value.status_code, exc.value.detail)  # 401 空 token
```

## 速查：参数化与覆盖率门禁（§20.4、§20.7）

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `@pytest.mark.parametrize("price,expected", cases())` | 函数供数，类似 JUnit `@MethodSource` | 参数名加引号，每行两个值；展开为 `test_price[0-422]` 等独立用例 |
| `@pytest.mark.parametrize("pid", [999, -1, 123456])` | 复用缺失 ID 测 GET、PUT、DELETE | 共 9 例；路径若限正数，`-1` 先触发 422 |
| `Field(gt=0)`、`Field(ge=0)` | 定义请求模型边界 | 价格 > 0、库存 ≥ 0，否则返回 422 |
| `--cov=ch20_assignment --cov-report=term-missing` | 追加到 pytest 命令，用 pytest-cov 查漏测行号 | `--cov-report=html` 生成 `htmlcov/index.html` |
| `--cov-fail-under=90` | 配合 `--cov`，不足 90% 则 CI 失败 | 行覆盖 100% 也弥补不了 `status_code in (201, 422)` 这种弱断言 |

## 例题：零价商品究竟被哪条规则拒绝？

给简化的 `POST /products` 传库存 0，价格依次为 `0.01、599、0、-1`。要求管理员得到 `201、201、422、422`；成功时核对写入人，拒绝时确认错误指向价格。撤销覆盖后，不带请求头提交合法商品必须得到 401。

只替换身份依赖，保留路由和请求校验。管理员 fixture 组合客户端与 `monkeypatch`。

![只在测试作用域内用 admin 替换鉴权。退出后，相同的匿名请求应重新得到 401。](../../web/assets/diagrams/ch20.svg)

```python
import pytest
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

app = FastAPI()

class Product(BaseModel):
    price: float = Field(gt=0)
    stock: int = Field(ge=0)

def current_user(authorization: str | None = Header(None)):
    if authorization != "Bearer alice":
        raise HTTPException(401, "需要登录")
    return "alice"

@app.post("/products", status_code=201)
def create(product: Product, user: str = Depends(current_user)):
    return {"price": product.price, "by": user}

@pytest.fixture
def api_client():
    with TestClient(app) as client:
        yield client

def grant_admin(patch):
    patch.setitem(app.dependency_overrides, current_user, lambda: "admin")

@pytest.fixture
def admin_client(api_client, monkeypatch):
    grant_admin(monkeypatch)
    return api_client

def cases():
    return [(0.01, 201), (599, 201), (0, 422), (-1, 422)]

@pytest.mark.parametrize("price,expected", cases())
def test_price(admin_client, price, expected):
    r = admin_client.post("/products", json={"price": price, "stock": 0})
    assert r.status_code == expected
    if expected == 201:
        assert r.json() == {"price": price, "by": "admin"}
    else:
        assert r.json()["detail"][0]["loc"] == ["body", "price"]
    print(price, r.status_code)

if __name__ == "__main__":
    with TestClient(app) as client:
        with pytest.MonkeyPatch.context() as patch:
            grant_admin(patch)
            for price, expected in cases():
                test_price(client, price, expected)
        r = client.post("/products", json={"price": 1, "stock": 0})
        assert r.status_code == 401
        print("撤销后", r.status_code)
```

网页显示这段脚本在本机的实测输出。直接执行时，退出 `context()` 即恢复鉴权。存为 `test_price.py` 交给 pytest 时，末段不运行，由 pytest 注入 fixture、展开四例。

> **Python 思路**：不用把 JUnit `@BeforeEach` 和 `@AfterEach` 搬进基类。获取资源的 fixture 用 `yield` 管理生命周期；`admin_client` 仅组合已有资源，下层负责清理，故可直接 `return`。

## 自测

**选做 Lab**：把例题改为测库存，固定价格 `1`，输入库存 `0、1、-1`。验收：依次为 `201、201、422`，最后一例的错误位置必须是 `["body", "stock"]`，撤销覆盖后仍为 401。

原题均为选练，推荐 `products_fixture`、`admin_client`、`price_validation_cases`。[原作业](./ch20_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
