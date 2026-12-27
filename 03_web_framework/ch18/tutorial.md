# Ch18 · 异步编程 async/await：协程、任务与并发 I/O

商品详情要查商品、价格、库存，三个独立下游各等 50 ms。逐个 `await` 仍要约 150 ms；一起发起，连接充足时总等待接近最慢一次，约 50 ms。如果查价必须先拿到商品的币种，就只能重叠其中独立的部分。

`asyncio` 用一个事件循环在一个线程上协作调度任务。不同于 Java 21 虚拟线程在许多阻塞 I/O 处由 JVM 自动挂起，Python 要显式 `await`；遇到尚未就绪的操作，当前任务才挂起，循环可以处理别的请求。

![detail(3) 并发查商品、价格和库存，gather 按传入顺序返回结果，与哪项先完成无关。](../../web/assets/diagrams/ch18.svg)

## 速查：从协程到结果

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `async def fetch(pid):` | 定义协程函数 | 调用 `fetch(3)` 只得到协程对象；丢弃未等待的协程会有警告 |
| `await fetch(3)` | 在当前任务中执行并取结果 | 普通 `def` 内写 `await` 是语法错误；连续等待两个新协程是串行 |
| `asyncio.run(main())` | 从同步脚本或测试启动并关闭事件循环 | 同线程已有循环时不能嵌套；FastAPI 异步端点直接 `await` |
| `await asyncio.sleep(0.05)` | 非阻塞等待 50 ms，模拟 I/O | `sleep(0)` 主动让出一次；`time.sleep` 会阻塞整个循环线程 |
| `task = asyncio.create_task(coro)` | 先提交任务，稍后再 `await task` | 类似 `supplyAsync` 的提交动作，不开新线程；保留引用并接收结果或异常 |
| `await asyncio.gather(a(), b())` | 调度多个协程，成功时按传入顺序返回列表 | 默认传播首个异常，不自动取消其余任务；取消未完成的聚合会取消未完成的子任务 |
| `await asyncio.gather(*jobs)` | 展开动态批次 | `jobs = [fetch(i) for i in ids]`；空批返回 `[]`，重复 ID 保留位置 |
| `await asyncio.gather(*jobs, return_exceptions=True)` | 等全部结束，逐项处理失败 | 异常对象也占原位置，不能把整批当成功数据 |
| `async with asyncio.TaskGroup() as group:` | 用 `group.create_task(coro)` 管理一组同生共死的任务 | 退出时等齐；子任务普通异常会取消同伴，清理后以 `ExceptionGroup` 抛出 |

## 速查：取消、限流与服务边界

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `task.cancel()` | 请求取消尚未完成的任务 | 不是强杀；通常在下一个挂起点收到 `asyncio.CancelledError`，仍要等待清理 |
| `async with asyncio.timeout(0.2):` | 为整段操作设 200 ms 预算 | 到期取消当前任务，在上下文外捕获 `TimeoutError`；包在信号量外则包含排队时间 |
| `await asyncio.wait_for(coro, timeout=0.2)` | 限制单次等待 | 超时会取消目标并等它清理，实际耗时可能超过预算 |
| `gate = asyncio.Semaphore(2)` | 用 `async with gate:` 限制同时在途的操作 | 所有调用必须共享同一把信号量；并发上限不等于每秒请求数 |
| `lock = asyncio.Lock()` | 保护跨挂起点的共享状态 | 读、等待、再写可能丢更新；同一循环内用 `async with lock:` 互斥 |
| `async def detail(pid: int):` | FastAPI 异步路由搭配异步驱动 | 可等待 `asyncpg` 或 HTTP；直接调 `requests.get` 会让同一循环上的健康检查也排队 |
| `def detail(pid: int):` | 端点主要依赖同步数据库或同步 HTTP | FastAPI 在线程池执行同步端点，不会自动卸载异步端点里直接调用的普通函数 |
| `await asyncio.to_thread(fn, arg)` | 异步调用链中隔离少量阻塞 I/O | 纯 Python 重计算不会因 `gather` 加速，需并行时考虑 `ProcessPoolExecutor` |
| `async with httpx.AsyncClient() as client:` | 管理异步 HTTP 客户端和连接池 | 复用客户端；`r = await client.get(url)` 后同步调用 `r.raise_for_status()`、`r.json()` |

## 经典写法：并发聚合商品详情，在进程内验收路由

Java 的 `CompletableFuture.allOf` 等待一组已有 Future，`gather` 还能调度传入的协程并直接解包结果。下面用 `sleep(0)` 代替三个下游的等待，HTTPX 的 `ASGITransport` 直接调用 FastAPI，无需监听端口或联网（依赖 `--extra web`）。

```python
import asyncio
import httpx
from fastapi import FastAPI, HTTPException

app = FastAPI()

async def read(table, pid):
    await asyncio.sleep(0)
    if pid not in table:
        raise LookupError(pid)
    return table[pid]

@app.get("/products/{pid}/aggregate")
async def detail(pid: int):
    try:
        product, price, stock = await asyncio.gather(
            read({3: "设计模式"}, pid), read({3: 75.5}, pid), read({3: 128}, pid)
        )
    except LookupError as exc:
        raise HTTPException(404, "商品不存在") from exc
    return {"product": product, "price": price, "stock": stock}

async def main():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for pid in (3, 999, "abc"):
            r = await client.get(f"/products/{pid}/aggregate")
            print(r.status_code, r.json() if r.is_success else pid)

asyncio.run(main())
```

依次得到 `200 {'product': '设计模式', 'price': 75.5, 'stock': 128}`、`404 999`、`422 abc`。前两次进入路由，最后一次在路径参数校验时就被拒绝。

## 经典写法：客户端断开，取消等待中的订阅

```python
import asyncio

async def receive(queue):
    try:
        return await queue.get()
    finally:
        print("订阅结束")

async def main():
    task = asyncio.create_task(receive(asyncio.Queue()))
    await asyncio.sleep(0)  # 让接收任务进入等待
    task.cancel()          # 模拟连接断开
    try:
        await task
    except asyncio.CancelledError:
        print("已取消", task.cancelled())

asyncio.run(main())
```

先打印“订阅结束”，再打印“已取消 True”。子任务用 `finally` 清理，不吞掉取消信号；发起取消的一方等它真正结束。

## 例题：批量查库存，验证并发上限

输入 `[3, 999, 2, 3]`，库存表为 `{3: 128, 2: 0}`。最多同时查两次，按输入顺序返回库存和实际峰值。缺失记为 `None`，售罄仍是 `0`。预期 `([128, None, 0, 128], 2)`；空批为 `([], 0)`。

```python
import asyncio

async def batch(ids):
    stocks = {3: 128, 2: 0}
    gate = asyncio.Semaphore(2)
    active = peak = 0

    async def lookup(pid):
        nonlocal active, peak
        async with gate:
            active += 1
            peak = max(peak, active)
            try:
                await asyncio.sleep(0)
                return stocks.get(pid)
            finally:
                active -= 1

    values = await asyncio.gather(*(lookup(pid) for pid in ids))
    return values, peak

print(asyncio.run(batch([3, 999, 2, 3])))
print(asyncio.run(batch([])))
```

> **Python 思路**：`gather` 管结果位置，信号量管进入下游的数量。把信号量建在 `lookup` 内会让每次调用各领两个名额。这里按批限流；若多个请求共用下游配额，应在应用生命周期内共享信号量。超大批次还要分批或用有界队列，避免一次创建全部任务。

## 自测

**选做**：让 ID `7` 用 `await asyncio.Event().wait()` 模拟迟迟不响应。在拿到名额后给单次查询加 `asyncio.timeout(0.05)`，只把超时项改为 `"超时"`。输入 `[7, 2, 999, 3]` 应得到 `(['超时', 0, None, 128], 2)`。

原题选练：`aggregate_product_info`、`aggregate_with_tasks`、`get_product_aggregate`。 [原作业](./ch18_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
