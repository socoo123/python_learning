# Ch13 · HTTP 客户端：httpx 调用 API

订单服务查库存超时，可以再查。换成「扣两件库存」呢？服务端可能已扣完，只是响应没送到。重试前先看**业务效果**和**失败阶段**。

`httpx` 的同步接口接近 `requests`，还提供异步客户端和 `MockTransport`，不用起服务就能核对实际发出的请求。

## 速查：连接池与超时

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `httpx.get(url)` | 临时查一次 | 顶层调用间不共享连接池 |
| `with httpx.Client(base_url=base, limits=limits, timeout=t) as c:` | 统一配置，复用连接 | `c.get("/products")` 用相对路径；退出时关闭池 |
| `httpx.Limits(max_connections=40, max_keepalive_connections=10)` | 控制池大小 | 总连接最多 40 条，其中空闲保活最多 10 条，不是 40 加 10 |
| `httpx.Timeout(3.0, connect=1.0, pool=0.2)` | 分阶段限制等待时间 | 等池中连接 0.2 秒，建连 1 秒，读、写各按每块等待 3 秒 |
| `client.get(url, timeout=2.0)` | 单次覆盖客户端超时 | HTTPX 默认超时为 5 秒；都不是整个调用的总时限 |
| `httpx.MockTransport(handler)` | 离线拦截请求 | `handler(req)` 可检查 `req.headers`、`req.read()`，再返回 `httpx.Response` |
| `async with httpx.AsyncClient() as c:` | 异步请求 | `r = await c.get(url)`；`r.json()` 不用 `await` |

`httpx.PoolTimeout` 表示等不到连接，先查并发量、慢请求和未关闭的流。`MockTransport` 绕过真实连接池，能测超时后的决策，不能验证池配置。

## 速查：请求、响应与错误

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `client.get(url, params=filters)` | 编码查询条件 | `{"tag": ["hot", "new"]}` → `?tag=hot&tag=new`；中文和 `&` 不用手拼 |
| `client.get(url, headers={"Authorization": f"Bearer {token}"})` | 单次认证 | 公共头可放在专用 `Client` 上；令牌从环境注入，不写入日志 |
| `client.post(url, json=product)` | 创建商品，自动序列化并设置 JSON 类型 | 201 且有响应体时，用 `r.json()["id"]` 取新编号 |
| `client.post(url, data=fields)` | 发送表单字典 | 编码成 `a=1&b=2`，不是 JSON |
| `client.post(url, files={"file": ("p.csv", payload)})` | multipart 上传 | 可传字节串或自行管理的文件对象 |
| `client.put(url, json={"stock": 8})` | 替换库存 | 重发仍是 8；作业的 `{"delta": -2}` 重发可能再扣两件 |
| `client.patch(url, json=changes)` | 局部修改 | 覆盖字段与追加元素的幂等性不同 |
| `client.delete(url)` | 删除资源 | 再删可能从 204 变 404；幂等指最终效果相同，不要求状态码相同 |
| `r.status_code` | 先识别约定的业务分支 | 查单件时 404 可表示下架；401 是认证失败，不能当作缺货 |
| `r.raise_for_status()` | 把非 2xx 转为 `httpx.HTTPStatusError` | 默认不跟随重定向，收到 3xx 也会抛；用 `exc.response.status_code` 排查 |
| `r.json()` | 把响应体解成 Python 对象 | 204 无正文，跳过解析；文本看 `r.text`，类型看 `r.headers.get("content-type")` |
| `with client.stream("GET", url) as r:` | 大文件分块下载 | 先检查状态，再用 `r.iter_bytes()` 逐块消费；退出时释放连接 |

## 经典写法：注入客户端，核对搜索条件

类似 Spring 注入共享的 OkHttpClient，启动时建客户端，停机时关闭。这里直接用函数传参。测试只换传输层，在接收端检查编码后的参数。

```python
import httpx

def search(client: httpx.Client, **filters):
    params = {k: v for k, v in filters.items() if v is not None}
    r = client.get("/products/search", params=params)
    r.raise_for_status()
    return r.json()

def inspect_request(req):
    assert req.method == "GET" and req.url.path == "/products/search"
    assert dict(req.url.params) == {"keyword": "键盘&A", "max_price": "0"}
    return httpx.Response(200, json=[])

transport = httpx.MockTransport(inspect_request)
with httpx.Client(base_url="https://shop.test", transport=transport) as c:
    print(search(c, keyword="键盘&A", max_price=0, category=None))  # []
```

> **Python 思路**：`**filters` 把关键字参数收成字典。只过滤 `None`；若写 `if v`，零元上限会消失，查免费商品就成了不限价。

## 例题：查商品时，最多发几次请求？

按编号 GET 商品，最多三次（含首次）。只在读超时、建连超时或 502/503/504 时再试；404 返回 `None`，其余错误或最后一次失败直接抛。读超时 → 503 → 200 应取到库存 8；401 → 200 必须停在 401。

超时直接抛异常，503 却返回响应，所以分开处理。测试函数 `replay` 把状态异常转回数字，连同调用次数一起核对。

![一次 GET 最多三次尝试。读超时和 503 可以重试，401 不能等到下一次的 200。](../../web/assets/diagrams/ch13.svg)

```python
import httpx

def lookup(client, product_id):
    for attempt in range(1, 4):
        try:
            r = client.get(f"/products/{product_id}")
        except (httpx.ConnectTimeout, httpx.ReadTimeout):
            if attempt == 3:
                raise
            continue
        if r.status_code == 404:
            return None
        if r.status_code in (502, 503, 504) and attempt < 3:
            continue
        r.raise_for_status()
        return r.json()

def replay(*events):
    queue = iter(events)
    seen = []
    def handle(req):
        event = next(queue)
        seen.append(event)
        if event == "慢":
            raise httpx.ReadTimeout("读超时", request=req)
        return httpx.Response(event, json={"stock": 8})

    with httpx.Client(base_url="https://shop.test", transport=httpx.MockTransport(handle)) as c:
        try:
            return lookup(c, 7), len(seen)
        except httpx.HTTPStatusError as exc:
            return exc.response.status_code, len(seen)

print(replay("慢", 503, 200), replay(404))
print(replay(401, 200), replay(503, 503, 504))
```

原作业重试所有 5xx 和 `httpx.TransportError`（含 `ConnectError`、`TimeoutException`）。例题排除了池耗尽等故障。上线时在总时限内做指数退避并加随机抖动；重发创建或增量扣减前，确认服务端按幂等键去重。

## 自测（选做）

改搜索示例：一次拉取 `(category, price, stock)` 为 `("书", 20, 9)`、`("键盘", 70, 1)`、`("书", 15, 2)` 的商品。按类目计数、累计售价（不乘库存），按总价降序应得 `[("键盘", 1, 70), ("书", 2, 35)]`。空数组返回 `[]`，503 应抛异常。

原题按需选练：想练重试，只看 `fetch_with_retry`（§13.7）即可。

[原作业](./ch13_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
