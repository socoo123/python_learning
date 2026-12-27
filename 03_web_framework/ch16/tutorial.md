# Ch16 · FastAPI 依赖注入：Depends 与请求生命周期

订单列表、下单、运营统计都要识别用户，只有统计要求管理员权限。用 `Depends` 拆开身份、权限和数据库会话，各端点按需组合，避免重复校验。

不同于 Spring 构造注入常用的单例 Bean，FastAPI 不靠组件扫描，而从函数签名建立依赖关系。每次请求先调用底层依赖，**返回值逐层注入，异常则截断调用。**

![401 和 403 都不会打开数据源；管理员查第 7 批得到 2 单共 350 分，查第 8 批遇到 404，两次都会关闭数据源。](../../web/assets/diagrams/ch16.svg)

## 速查：声明、取值与挂载范围

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `user: dict = Depends(current_user)` | 注入函数返回值 | 传函数本身；写 `current_user()` 会提前调用 |
| `user: Annotated[dict, Depends(current_user)]` | 用类型标注声明依赖 | `typing.Annotated` 可配合类型别名复用 |
| `x_token: str \| None = Header(None)` | 读取 `X-Token`，下划线转连字符 | 缺头交给依赖判 401；设为必填则先报 422 |
| `Header(alias="X-API-Key")` | 自定义请求头名 | 不区分大小写 |
| `size: int = Query(10, ge=1, le=100)` | 依赖内校验查询参数 | 传 101 → 422；依赖也能按同名参数接收路径值 |
| `p: Page = Depends(Page)` | 解析构造参数，注入实例 | 也可用 `Depends(get_pagination)` 注入工厂返回的对象 |
| `raise HTTPException(401, "未认证")` | 缺失或无效令牌，阻止端点执行 | `return` 异常对象不会短路 |
| `def require_admin(user=Depends(current_user)):` | 嵌套依赖，先认证再授权 | 已认证但角色不足 → 403 |
| `@app.get("/stats", dependencies=[Depends(require_admin)])` | 单个端点只做检查 | 要取返回值则用参数注入 |
| `APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])` | 整组路由鉴权 | 用 `app.include_router(router)` 挂载 |
| `FastAPI(dependencies=[Depends(check_key)])` | 检查所有业务路由 | 有公开接口时优先分组 |

## 速查：生命周期与测试替换

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `Depends(get_db, use_cache=True)` | 默认同请求复用同一依赖结果 | 鉴权和端点共享会话，跨请求重新解析 |
| `Depends(get_db, use_cache=False)` | 此处跳过读缓存，重新调用 | 需要同一事务时不要重开会话 |
| `yield session` | 生成器暂停，借出会话 | 在 `try` 中让出一次，`finally` 里 `session.close()`；`return` 无退出阶段 |
| `Depends(get_db, scope="function")` | 端点结束、发响应前释放资源 | 本项目 `yield` 默认 `scope="request"`，发完响应才清理，适合流式读取 |
| `app.dependency_overrides[current_user] = fake_user` | 测试时替换依赖 | 键是原函数对象，值是替代函数，不是返回值 |
| `patch.dict(app.dependency_overrides, {current_user: fake_user})` | 退出 `with` 自动恢复覆盖表 | 对整个应用生效；并发测试要隔离实例 |
| `TestClient(app).get(url, headers=headers)` | 进程内走路由、校验和注入 | 直接调用端点函数不会解析 `Depends` |

## 经典写法：用类收拢分页规则

类似 Spring 的参数对象，`Page` 同时负责声明输入和计算偏移。`@property` 把方法暴露成只读属性，访问 `p.offset` 不加括号。下面的 `mine` 是按当前用户过滤并按订单号排好序的结果。

```python
from fastapi import Depends, FastAPI, Query
from fastapi.testclient import TestClient

app = FastAPI()

class Page:
    def __init__(self, page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100)):
        self.page, self.size = page, size

    @property
    def offset(self):
        return (self.page - 1) * self.size

@app.get("/orders")
def orders(p: Page = Depends(Page)):
    mine = [1, 2, 5]
    return {"total": len(mine), "items": mine[p.offset:p.offset + p.size]}

with TestClient(app) as client:
    print(client.get("/orders?page=2&size=2").json())  # {'total': 3, 'items': [5]}
    print(client.get("/orders?page=0").status_code)   # 422
```

真实列表同时注入 `user`、`db` 和 `p`。先按 `user["username"]` 过滤，再计数、分页，否则可能缺项或泄露全站总数。详情按 ID 查，找不到返回 404，属于别人返回 403，防止水平越权。

`@app.post("/orders", status_code=201)` 只收商品和金额，`amount: float = Field(gt=0)` 拒绝非正数（422）。从注入身份取下单人，用会话写入 `pending` 订单，不信请求体自报的用户名。

## 例题：只有管理员能读取批次报表

`GET /admin/stats/{batch}` 按批次汇总全站订单，金额单位为分。令牌缺失或无效返回 401，普通用户返回 403，以上请求都不能打开数据源。管理员查第 7 批应得到 2 单、合计 350 分，两种状态各 1 单；查第 8 批返回 404。两次打开都必须对应一次关闭。

把权限检查放在路由装饰器上，数据源放在参数里。用内存 CSV 代替外部文件，既能观察真实的 `close()`，又不需要联网或写盘。

```python
from collections import Counter
from csv import DictReader
from io import StringIO
from unittest.mock import patch
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

app = FastAPI()
tokens = {"a": {"role": "user"}, "m": {"role": "admin"}}
audit = []

def current_user(x_token: str | None = Header(None)):
    if x_token not in tokens:
        raise HTTPException(401, "未认证")
    return tokens[x_token]

def require_admin(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "需要管理员权限")

def rows():
    source = StringIO("batch,status,cents\n7,paid,100\n7,pending,250\n")
    audit.append("open")
    try:
        yield DictReader(source)
    finally:
        source.close()
        audit.append("close")

@app.get("/admin/stats/{batch}", dependencies=[Depends(require_admin)])
def stats(batch: int, data=Depends(rows)):
    counts, cents = Counter(), 0
    for row in data:
        if int(row["batch"]) == batch:
            counts[row["status"]] += 1
            cents += int(row["cents"])
    if not counts:
        raise HTTPException(404, "批次不存在")
    return {"orders": counts.total(), "cents": cents, "by_status": counts}

with TestClient(app) as client:
    for key, batch in [(None, 7), ("bad", 7), ("a", 7), ("m", 7), ("m", 8)]:
        headers = {} if key is None else {"X-Token": key}
        res = client.get(f"/admin/stats/{batch}", headers=headers)
        print(res.status_code, res.json())
    print(audit)  # ['open', 'close', 'open', 'close']
    with patch.dict(app.dependency_overrides, {current_user: lambda: {"role": "user"}}):
        print(client.get("/admin/stats/7").status_code)  # 403
    print(client.get("/admin/stats/7").status_code)      # 401
```

前五次依次为 `401、401、403、200、404`。最后两次都不带令牌：只替换身份，真实角色检查仍会拒绝普通用户（403）；恢复后身份未知（401）。

> **Python 思路**：FastAPI 像 `contextlib.contextmanager` 一样驱动生成器。端点异常会回到 `yield` 处，跳过其后的普通语句；清理放进 `finally` 才相当于 Java 的 `try-with-resources`。

## 自测

**选做 Lab：验证同请求复用。** 给例题新增一个也声明 `data=Depends(rows)` 的依赖，只读取 `data.fieldnames`，不要消耗数据行。让 `stats` 同时接收它和原来的 `data`。清空日志后，用 `X-Token: m` 连查两次第 7 批：两次都应返回 350 分，日志恰好两对 `open、close`，而非四对。

原题均为选练，推荐 `get_db`、`require_admin`、`list_orders`。[原作业](./ch16_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
