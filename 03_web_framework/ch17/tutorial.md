# Ch17 · FastAPI 中间件、请求追踪、CORS 与异常处理

商城前端报「跨域失败」，服务端却有一条 500。两者可能是同一次请求：后端出错时没带跨域响应头，浏览器就不让页面读取错误详情。怎样让前端拿到可报障的请求 ID，又不把堆栈发给用户？

用中间件统一做计时、追踪和拦截，像 Servlet Filter；用异常处理器把业务判断翻译成 HTTP 响应，像 Spring 的 `@ControllerAdvice`。关键是看清**谁生成响应，它还会经过哪几层**。

## 一次请求的三条返回路径

原作业按 CORS → 访问日志 → 维护开关注册。用户中间件**后注册的在外层**，请求由外向内，响应反向返回。

![业务 404 和成功响应都带耗时头；维护 503 没开始计时，程序故障 500 则跳过了计时层的回程。](../../web/assets/diagrams/ch17.svg)

业务 404 已经在内层变成响应，所以有耗时头。维护 503 根本没进计时层。程序异常则从 `await call_next(request)` 抛出，跳过后面的加工，由更外层的 `ServerErrorMiddleware` 调用兜底处理器。要在异常时也做清理用 `try/finally`，但此时不一定有响应可改。

## 速查：中间件与请求追踪

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `@app.middleware("http")` | 注册 HTTP 请求拦截器 | 装饰 `async def`，参数为 `request, call_next` |
| `response = await call_next(request)` | 放行，取得下游响应 | 不加 `await` 只得到协程；加工后要 `return response` |
| `request.method`、`request.url.path` | 记方法和路径，判断探活 | `/health?full=1` 的路径仍是 `/health` |
| `time.perf_counter()` | 用单调钟测间隔 | 两次差值乘 1000 得毫秒；别用可能校时的 `time.time()` |
| `request.state.rid = uuid4().hex` | 在当前请求内共享追踪 ID | 从 `uuid` 导入；不要用模块变量存当前 ID，多个请求会串号 |
| `response.headers["X-Request-ID"] = rid` | 让客户端用 ID 关联服务端日志 | 跨域脚本还需要 `expose_headers` |
| `return JSONResponse(content=body, status_code=503)` | 直接短路，阻止下游写操作 | 第一个位置参数是响应体；执行完业务再改状态码已太晚 |

## 速查：业务拒绝、校验失败与程序故障

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `raise HTTPException(status_code=401, detail="请登录")` | 一次性的 HTTP 拒绝 | 默认返回 `detail`；别用 200 包错误体 |
| `@app.exception_handler(ProductMissing)` | 按自定义异常类型统一映射 | 处理器接收 `request, exc`，从实例取商品 ID，返回 404 |
| `x_username: str \| None = Header(default=None)` | 读取作业的 `X-Username` | 缺失为 `None`；生产用 `Depends(get_current_user)` 获取已验证身份 |
| `@app.post("/products", status_code=201)` | 声明创建成功状态 | ID 已存在则报 409，不覆盖原商品；并发时靠数据库唯一约束 |
| `@app.exception_handler(RequestValidationError)` | 定制 FastAPI 入参校验错误 | 路径整数传 `abc` 或价格违反 `Field(gt=0)` → 422，未进入端点 |
| `@app.exception_handler(Exception)` | 未预料的异常统一转 500 | 生产用 `FastAPI(debug=False)`；响应只给通用文案 |
| `logger.error("rid=%s", rid, exc_info=exc)` | 在服务端保留异常堆栈 | `str(exc)` 可能含路径或 SQL，不应发给客户端 |
| `TestClient(app, raise_server_exceptions=False)` | 在进程内检查 500 响应 | 默认客户端会重新抛出服务端异常 |

作业中，查询缺失抛 `NotFoundError`（404）；删除先查存在，再查归属，不符抛 `PermissionDeniedError`（403），通过才删除；重复创建抛 `ConflictError`（409）。别用内置的 `PermissionError` 表示业务拒绝。若连**未匹配路由**的 404 和校验 422 也要统一成 `error`、`message`，还需分别处理 `starlette.exceptions.HTTPException` 和 `fastapi.exceptions.RequestValidationError`。

## 速查：CORS 跨域资源共享

协议、主机、端口任一不同即跨源。CORS 约束的是浏览器脚本读取响应的权限，不能替代鉴权。以下配置传给 `fastapi.middleware.cors.CORSMiddleware`。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `app.add_middleware(CORSMiddleware, allow_origins=[origin])` | 放行指定前端源 | `http://localhost:5173` 与 `http://localhost:8000` 不同源 |
| `allow_methods=["GET", "DELETE"]` | 声明预检允许的方法 | 浏览器用 `OPTIONS` 和 `Access-Control-Request-Method` 询问 |
| `allow_headers=["X-Username"]` | 允许客户端发送自定义请求头 | 对应预检的 `Access-Control-Request-Headers` |
| `expose_headers=["X-Request-ID"]` | 允许前端 JS 读取自定义响应头 | 与允许发送请求头是两个方向 |
| `allow_credentials=True` | 允许跨源携带凭据 | 带 Cookie 时列明源、方法和头；允许源不能返回 `*` |
| `CORSMiddleware(app, allow_origins=[origin])` | 从外面包住整个应用 | 让允许源也能读取维护 503 和兜底 500；对外提供包装后的应用 |

## 经典写法：维护时保留探活，跳过业务计时

```python
from time import perf_counter
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

app = FastAPI()
maintenance = True
access = []

@app.middleware("http")
async def measure(request, call_next):
    start = perf_counter()
    response = await call_next(request)
    response.headers["X-Process-Time-ms"] = f"{(perf_counter() - start) * 1000:.2f}"
    access.append(f"{request.method} {request.url.path} -> {response.status_code}")
    return response

@app.middleware("http")
async def guard(request, call_next):
    if maintenance and request.url.path != "/health":
        return JSONResponse({"error": "Maintenance", "message": "维护中"}, status_code=503)
    return await call_next(request)

@app.get("/health")
def health():
    return {"status": "ok"}

with TestClient(app) as client:
    for path in ("/products/1", "/health"):
        r = client.get(path)
        print(path, r.status_code, "X-Process-Time-ms" in r.headers)
    print(access)
```

依次得到 `503 False`、`200 True`，日志只有 `GET /health -> 200`。这里测到的是下游交回响应的时间，不含完整流式传输。

> **Python 思路**：与 Java 过滤器链不同，`call_next` 会交回响应对象。把拒绝分支写成提前 `return`，正常分支才 `await`。函数只读模块开关不用 `global`，但这个开关不会跨进程同步。

## 例题：让前端凭请求 ID 报障

**输入与要求**：允许源 `http://localhost:5173` 依次请求不存在的商品 `/products/9` 和故障接口 `/boom`。前者应返回 `404 NotFound`，后者返回 `500 InternalServerError`。两次都要能跨域读取请求 ID；用第二个 ID 能查到「磁盘满了」的堆栈，但响应中不能有这句话。

**解法**：入口生成 ID。业务异常交给内层处理器，正常回程补头；500 不走正常回程，兜底处理器从同一请求的 `state` 取 ID 自己补头。最外面再包 CORS。用内存日志核对，不启动服务器。

```python
import logging
from io import StringIO
from uuid import uuid4
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

app = FastAPI(debug=False)
origin = "http://localhost:5173"
logs = StringIO()
logger = logging.Logger("shop")
logger.addHandler(logging.StreamHandler(logs))
products = {1: "机械键盘"}

class ProductMissing(Exception):
    def __init__(self, pid):
        self.pid = pid

@app.middleware("http")
async def trace(request, call_next):
    request.state.rid = uuid4().hex
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.rid
    return response

@app.exception_handler(ProductMissing)
async def missing(request, exc):
    body = {"error": "NotFound", "message": f"商品 {exc.pid} 不存在"}
    return JSONResponse(body, status_code=404)

@app.exception_handler(Exception)
async def unexpected(request, exc):
    rid = request.state.rid
    logger.error("rid=%s %s %s", rid, request.method, request.url.path, exc_info=exc)
    body = {"error": "InternalServerError", "message": "服务内部错误，请稍后重试"}
    return JSONResponse(body, status_code=500, headers={"X-Request-ID": rid})

@app.get("/products/{pid}")
def product(pid: int):
    if pid not in products:
        raise ProductMissing(pid)
    return {"name": products[pid]}

@app.get("/boom")
def boom():
    raise RuntimeError("磁盘满了")

api = CORSMiddleware(app, allow_origins=[origin], expose_headers=["X-Request-ID"])
with TestClient(api, raise_server_exceptions=False) as client:
    for path in ("/products/9", "/boom"):
        r = client.get(path, headers={"Origin": origin})
        rid = r.headers["X-Request-ID"]
        assert r.headers["Access-Control-Allow-Origin"] == origin
        assert "X-Request-ID" in r.headers["Access-Control-Expose-Headers"]
        print(r.status_code, r.json()["error"], r.json()["message"])
    log = logs.getvalue()
    print("故障可追踪：", rid in log and "Traceback" in log and "磁盘满了" in log)
    print("内部信息泄露：", "磁盘满了" in r.text)
```

前两行分别说明「商品 9 不存在」和「服务内部错误，请稍后重试」，末两项应为 `True`、`False`。`TestClient` 不执行浏览器的同源策略，所以要直接核对允许源和暴露头，不能只看状态码。

## 自测

**选做**：把例题的 `api` 配置改成允许 `GET`、`DELETE` 和请求头 `X-Username`。用 `client.options("/products/1", headers=h)` 预检，`h` 包含 `Origin`、`Access-Control-Request-Method: DELETE` 和 `Access-Control-Request-Headers: X-Username`。白名单源应得 200 且允许源头等于该源；只换成 `https://evil.example` 应得 400 且无 `Access-Control-Allow-Origin`。预检通过不代表存在 DELETE 路由。

原题选练：`log_requests`、`maintenance_guard`、`handle_unexpected`。 [原作业](./ch17_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
