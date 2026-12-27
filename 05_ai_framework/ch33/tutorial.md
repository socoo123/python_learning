# Ch33 · 用 FastAPI 封装 AI 服务：SDK 注入、限流与 SSE

商城客服每天收到八千次“能退货吗”，也有人问“我的订单到哪了”。前者可以复用答案，后者即使一字不差，也不能把甲的物流信息发给乙。该怎么省钱，又不串数据？

让 App 只调 `POST /chat`。FastAPI 在服务端保管密钥、验证身份、控制用量；后面接单个模型、检索增强问答（RAG）或 Agent，都不必让前端跟着换 SDK。先分清两本账：**请求配额管访问，Token 用量管模型成本**。命中应用缓存也占一次请求，但不新增模型调用。

![每人限两次时，A 第二次提问即使命中缓存也会用掉最后一次配额，第三次直接返回 429。](../../web/assets/diagrams/ch33.svg)

## 速查：路由、依赖与 SDK

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `@app.post("/chat")` | 注册聊天入口 | 参数 `body: ChatRequest` 用 Pydantic 模型接 JSON，返回字典默认转 JSON |
| `class ChatRequest(BaseModel)` | 声明请求约束 | `query: str` 缺失返回 422，不进路由函数；拒绝空串可用 `Field(min_length=1)` |
| `@app.get("/health")` | 给负载均衡器探活 | 返回 `{"status": "ok"}`，不查知识库、不调模型 |
| `Depends(get_llm)` | 把模型选择移出路由 | 传函数而非 `get_llm()`；依赖默认在同一请求内复用，不是进程单例 |
| `app.dependency_overrides[get_llm] = factory` | 测试时替换提供者 | 键是原函数对象；独立测试应用结束后用 `.clear()` 清理覆盖表 |
| `TestClient(app)` | 进程内验证 HTTP 契约 | `client.post("/chat", json={}).status_code` → `422`，不用开端口 |
| `FastAPI(lifespan=lifespan)` | 跨请求复用 SDK 连接池 | 在异步上下文管理器内创建客户端，`yield` 后关闭；依赖返回包装它的适配器 |
| `Anthropic()` | 同步客户端读取服务端 `ANTHROPIC_API_KEY` | 同步 SDK 配 `def` 路由，FastAPI 在线程池执行；`async def` 配 `AsyncAnthropic()` 和 `await` |
| `client.messages.create(model=model, max_tokens=512, messages=msgs)` | 由适配器调用 Anthropic | `msgs = [{"role": "user", "content": query}]`；取 `resp.content` 中 `type == "text"` 的块，别假设工具调用也是文本 |
| `resp.usage.input_tokens` | 按模型统计实际输入用量 | 输出看 `resp.usage.output_tokens`；普通调用按输入、输出分别乘对应单价再相加 |

> **Python 思路**：Spring 的 Service 可以换成一个接收 `llm` 参数的普通函数。对象只要有约定的 `ask(query) -> str` 方法就能替换，不必继承同一个类；需要静态检查时用 `typing.Protocol` 描述这个约定。真实计费用量也要从适配器传回，不能只留下文本。

## 速查：请求配额、精确缓存与流控

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `ledger.get(user, 0)` | 查询已放行次数 | 新用户从 0 起；先判断 `used >= limit`，只给放行的请求加一 |
| `raise HTTPException(429, "配额已用完")` | 让客户端识别限流 | 已知恢复时间可传 `headers={"Retry-After": "60"}`，不要返回 200 错误文案 |
| `key in cache` | 精确匹配字典键 | 仅公共且固定的 FAQ 可只用问题；个性化回答要纳入租户、用户、权限、上下文及模型与知识版本，无法安全复用就不缓存 |
| `{**result, "cached": hit}` | 给本次响应追加命中标记 | 浅拷贝到新字典，不把第一次的 `False` 存回缓存 |
| `max(1, len(reply) // 2)` | 离线估算回复 Token | `"echo:你好"` → 3，空串 → 1；只为手算，不是分词器或账单 |
| `async with client.messages.stream(model=model, max_tokens=512, messages=msgs) as s:` | 从异步 SDK 获取真实增量 | `async for text in s.text_stream:` 逐段取；同步版用 `with` 和 `for` |
| `StreamingResponse(events(chunks), media_type="text/event-stream")` | 把生成器包装成 SSE 响应 | 空行结束一条事件；`[DONE]` 是双方约定，不是协议必需字段 |
| `async with asyncio.timeout(15):` | 限制异步等待总时长 | 在块外捕获 `TimeoutError`；流式读取要覆盖迭代过程，不只是构造响应 |
| `asyncio.Semaphore(8)` | 限制同时占用模型的请求数 | 同一进程共享，用 `async with slots:` 包住整个调用或流；排队也要有期限 |
| `asyncio.Queue(maxsize=16)` | 让慢消费者反向限制生产者 | 队列满时 `await q.put(chunk)` 等待，消费者 `await q.get()` 腾出位置 |

## 经典写法：用生成器发送 SSE 事件

普通 JSON 等全文完成才返回。SSE 类似 Spring 的 `SseEmitter`，Python 用 `yield` 逐条交付。这里用两段固定文本检查协议，第二段自带换行；用 JSON 字符串编码，避免正文里的换行破坏事件边界。

```python
import json
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

app = FastAPI()

def events(chunks):
    for text in chunks:
        yield f"data: {json.dumps(text, ensure_ascii=False)}\n\n"
    yield "data: [DONE]\n\n"

@app.post("/chat/stream")
def stream():
    return StreamingResponse(events(["已", "发货\n明日到"]), media_type="text/event-stream")

with TestClient(app) as client:
    r = client.post("/chat/stream")
    print(r.headers["content-type"].split(";")[0])
    print(r.text, end="")
```

应看到 `text/event-stream` 和三条事件，第二条是 `data: "发货\n明日到"`。这只验证格式，不证明首字更快。**先等 `ask()` 返回全文再拆字，无法降低首字延迟**。上线要直接转发 SDK 的增量；浏览器原生 `EventSource` 使用 GET，POST 用 `fetch` 读 `ReadableStream`，按空行组装事件，不能假设一次读取就是一条。

流式入口同样先鉴权、限流。上游超时且还没发响应头时可返回 504；已发 200 后只能发约定的错误事件或中断流，不能再改状态码。优先按需拉取下一段；若另起任务预读，用有界队列做背压。客户端断开时取消生产任务、关闭上游流，别缓存半截答案。

## 例题：重复提问，谁消耗了模型额度？

**输入与要求**：先发空对象，再让 A、A、A、B 依次问“你好”。每人最多放行两次，不设时间窗；同一用户同一问题才可复用。验证状态码、命中标记和实际调用次数。例题只模拟身份，生产必须从认证结果取用户，不能信任请求体自报的 `user`。

**思路**：路由先扣请求配额，再查 `(用户, 问题)`。业务函数只负责生成回复和估算长度。用依赖覆盖把所有请求接到同一个可计数的离线回声对象上，独立核对是否真的少调用了模型接口。

```python
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

app = FastAPI()
ledger, cache = {}, {}

class Question(BaseModel):
    query: str
    user: str = "guest"

class Echo:
    def __init__(self):
        self.calls = 0

    def ask(self, query):
        self.calls += 1
        return "echo:" + query

def get_llm():
    return Echo()

def answer(llm, query):
    reply = llm.ask(query)
    return {"reply": reply, "tokens": max(1, len(reply) // 2)}

@app.post("/chat")
def chat(body: Question, llm=Depends(get_llm)):
    used = ledger.get(body.user, 0)
    if used >= 2:
        raise HTTPException(429, "配额已用完")
    ledger[body.user] = used + 1
    key = (body.user, body.query)
    hit = key in cache
    if not hit:
        cache[key] = answer(llm, body.query)
    return {**cache[key], "cached": hit}

probe = Echo()
app.dependency_overrides[get_llm] = lambda: probe
try:
    with TestClient(app) as client:
        print(client.post("/chat", json={}).status_code)
        for user in "AAAB":
            r = client.post("/chat", json={"user": user, "query": "你好"})
            print(user, r.status_code, r.json())
        print(ledger, probe.calls)
finally:
    app.dependency_overrides.clear()
    ledger.clear()
    cache.clear()
```

**核对**：依次为 `422`、`A 200 未命中`、`A 200 命中`、`A 429`、`B 200 未命中`。最后打印 `{'A': 2, 'B': 1} 2`。三次成功响应都显示 `tokens: 3`，但只有两次生成，新增输出估算为 **6 而非 9**。若把缓存查询提前，A 第三次就可能绕过限流。

字典只适合这组串行请求。多实例要共享带 TTL 的缓存；限流可用 Redis 原子执行检查与扣减，按滑动窗口或令牌桶恢复额度。分钟级周报不宜一直占着 HTTP 连接：交给 Celery 或 ARQ，入队成功返回 `202` 和 `task_id`，客户端轮询 `GET /tasks/{id}`。

## 自测

**选做 Lab**：给例题增加租户字段，让配额和缓存同时隔离。空状态下，同一问题依次来自 `X/A、X/A、Y/A、X/A、Y/A`。应为未命中、命中、未命中、429、命中；两个租户各放行 2 次，`probe.calls == 2`。

原题均选练：`chat_with_cache`、`handle_chat`、`handle_chat_stream`。 [原作业](./ch33_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
