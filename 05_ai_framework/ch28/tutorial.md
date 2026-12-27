# Ch28 · LLM SDK 调用：OpenAI 与 Anthropic

运营点「再短一点」，模型却反问要改什么；生成任务超时，账单仍有费用。排查商品文案服务，要看**发了哪些消息、每次尝试用了多少 token**。

官方 SDK 类似 Java HTTP 客户端加 Jackson，封装鉴权、序列化和重试。除非要控制底层协议，优先用 SDK；历史和记账仍由业务管理。

![把原问题、初稿和改写要求一起发给 Anthropic；收到响应后按用量记账，再看结束原因决定如何处理文案。](../../web/assets/diagrams/ch28.svg)

## 速查：发消息与取回文案

联网接口需 `ai` 可选依赖。`model` 是模型 ID，`rule` 是规则字符串，`msgs` 是对话列表，`r` 是非流式响应。密钥不进代码或日志。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `o = openai.OpenAI()` | 创建 OpenAI 客户端 | 默认读环境变量 `OPENAI_API_KEY` |
| `a = anthropic.Anthropic()` | 创建 Anthropic 客户端 | 默认读 `ANTHROPIC_API_KEY` |
| `{"role": "user", "content": prompt}` | 表达本轮用户输入 | 上一轮模型回复用 `assistant`，别把规则拼进商品资料 |
| `o.responses.create(model=model, instructions=rule, input=msgs, max_output_tokens=100)` | OpenAI Responses 传规则和对话 | 新接入可选；`input` 也能直接传单轮文本 |
| `r.output_text` | 取 Responses 聚合文本 | 检查 `r.status`；`incomplete` 时看 `r.incomplete_details` |
| `o.chat.completions.create(model=model, messages=msgs, max_completion_tokens=100)` | 调 OpenAI Chat Completions | 规则放消息列表首条，支持的模型用 `developer`，旧模型用 `system` |
| `r.choices[0].message.content` | 取 Chat 第一条候选文案 | `finish_reason` 在候选上；`length` 表示截断，工具调用时正文可能为 `None` |
| `a.messages.create(model=model, system=rule, messages=msgs, max_tokens=100)` | 调 Anthropic Messages | `system` 单独传，`max_tokens` 必填；上限单位不是汉字 |
| `r.content` | 读取 Anthropic 内容块 | 仅拼 `b.type == "text"` 的 `b.text`；`r.stop_reason == "tool_use"` 时需处理工具请求 |
| `openai.AsyncOpenAI()` | 异步服务避免阻塞事件循环 | Anthropic 用 `anthropic.AsyncAnthropic()`；调用对应的 `create` 要加 `await` |

## 速查：预算、用量与错误重试

Token 是分词单位。规则、历史和问题都占上下文窗口，需给输出留空间。作业用 `max(1, len(text) // 4)` 粗估英文，中文易低估。事后看 `u = r.usage`。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `a.messages.count_tokens(model=model, system=rule, messages=msgs)` | 生成前估 Anthropic 输入量 | 联网返回 `.input_tokens`，不要漏掉规则 |
| `tiktoken.encoding_for_model(model).encode(text)` | 本地分词估 OpenAI 文本长度 | 另装 `tiktoken`，对结果取 `len`；单段文本不含消息封装开销 |
| `u.prompt_tokens, u.completion_tokens` | 拆分 Chat 输入、输出量 | 只看 `u.total_tokens` 无法按两种单价结算 |
| `u.input_tokens, u.output_tokens` | 读 Responses 或 Anthropic 用量 | Anthropic 若启用缓存，另看 `cache_creation_input_tokens` 和 `cache_read_input_tokens` |
| `o.with_options(timeout=8.0, max_retries=0)` | 业务层接管重试，关闭 SDK 重试 | `a.with_options` 同理；两层各尝试 3 次，最多发 9 次 |
| `openai.APITimeoutError` | 识别超时 | 另一家为 `anthropic.APITimeoutError`；没收到回复不代表服务端没生成 |
| `anthropic.RateLimitError` | 识别 429 限流 | OpenAI 用 `openai.RateLimitError`；临时限流按 `Retry-After` 等待，额度耗尽先处理配额 |
| `openai.APIStatusError` | 按 HTTP 状态分流 | `anthropic.APIStatusError` 也有 `status_code`；瞬时 5xx 可退避，400 改参数、401 查密钥 |

## 经典写法：给同一版文案分叉改写

显式管理历史时，要重发原问题和答案。先拼接存档的 Anthropic 文本块，再构造两次独立请求。

```python
p = {"name": "机械键盘", "category": "电脑外设", "price": 599}
prompt = f"用活泼语气写一句文案：{p['name']}，{p['category']}，¥{p['price']}"
blocks = [{"type": "text", "text": "敲出"}, {"type": "text", "text": "好心情"}]
draft = "".join(b["text"] for b in blocks if b["type"] == "text")
history = [{"role": "user", "content": prompt},
           {"role": "assistant", "content": draft}]

def rewrite(request):
    return [*history, {"role": "user", "content": request}]

short, formal = rewrite("再短一点"), rewrite("更正式")
print(short[1]["content"], short[-1]["content"], formal[-1]["content"])
print(len(history), len(short), len(formal))
```

> **Python 思路**：`[*history, msg]` 复制外层列表再追加，旧字典仍共享。对象读 `b.text`，字典读 `b["text"]`；作业用 `getattr(r, "content", r)` 兼容纯字符串，遇到字符串直接返回。

## 经典写法：只重试指定异常

像传 Java `Supplier` 一样传入一次调用。离线只记录退避秒数；线上换成 SDK 异常和真正的等待函数，加抖动和总时限。

```python
def retry(call, errors, wait):
    for n in range(3):
        try:
            return call()
        except errors:
            if n == 2:
                raise
            wait(2 ** n)

events, delays = iter(["超时", "超时", "完成"]), []
def attempt():
    event = next(events)
    if event == "超时":
        raise TimeoutError
    return event

print(retry(attempt, (TimeoutError,), delays.append))
print(delays)
```

`except errors` 只捕获指定异常，裸 `raise` 原样抛出。别把入库、通知也包进重试。

## 例题：重算一批改写请求的成本

输入两条用量和一次超时。假设 Chat、Anthropic 每百万 token 的输入/输出美元价分别为 `2/8`、`3/15`，无缓存。预算 0.007 美元。求已知成本、缺失条数和预算结论。

**思路**：每百万 token 收 2 美元，即每 token 收 2 微美元，可用整数累计。已知成本超预算就告警；否则缺用量时不能断言未超支。

```python
rates = {"chat": (2, 8), "messages": (3, 15)}
rows = [
    ("chat", {"prompt_tokens": 1200, "completion_tokens": 100}),
    ("messages", {"input_tokens": 800, "output_tokens": 80}),
    ("chat", None),
]
budget = 7000
cost = missing = 0
for api, usage in rows:
    if usage is None:
        missing += 1
        continue
    if api == "chat":
        sent, received = usage["prompt_tokens"], usage["completion_tokens"]
    else:
        sent, received = usage["input_tokens"], usage["output_tokens"]
    price_in, price_out = rates[api]
    cost += sent * price_in + received * price_out

verdict = "超支" if cost > budget else ("待核对" if missing else "预算内")
assert (cost, missing, verdict) == (6800, 1, "待核对")
print(f"已知 {cost / 1_000_000:.6f} 美元，缺 {missing} 条，{verdict}")
```

手算：`1200×2 + 100×8 = 3200`，`800×3 + 80×15 = 3600`，共 **0.006800 美元**，缺一条待核对。线上按模型和生效日期查价。

## 自测（选做）

给例题增加 `responses`，沿用 Chat 单价。追加 `("responses", {"input_tokens": 100, "output_tokens": 25})`，保留超时记录。验收：`(7200, 1, "超支")`。再把预算调至 7200 并删除超时记录，结果应为 `(7200, 0, "预算内")`。

原题选练：用 `with_retry` 检查最后一次失败时会不会多等一轮。[原作业](./ch28_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
