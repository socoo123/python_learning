# Ch32 · Agent 开发：Tool Use / ReAct

「机械键盘还有货吗？」用户只给商品名，库存服务却只认 SKU。若固定查商品再查库存，直接写工作流。若客服还要答包邮政策、跟踪订单，下一步取决于问题和查到的事实，可让 Agent 在运行时选工具。

ReAct 循环交替进行决策（Reason）、调用（Act）和观察（Observation）。模型提出动作，服务端控制权限和预算。工具返回「有货」只是观察，不是最终答复。

![查商品和查库存各占一轮，回答还要一轮；只给两轮预算，即使已查到库存也只能返回「预算耗尽」。](../../web/assets/diagrams/ch32.svg)

## 速查：注册、解析与派发

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `def register(*funcs):` | 任意个函数收成元组 | 传 `lookup`，不是 `lookup()` |
| `{f.__name__: f for f in funcs}` | 按名字注册工具 | 空输入得 `{}`；同名覆盖，多个 `lambda` 都叫 `<lambda>` |
| `text.strip().startswith("ANSWER:")` | 识别答案 | 切掉前缀再 `strip()`，保留内部空格 |
| `rest.partition("ARGS:")` | 只在首处分割 | 返回 `(前段, 分隔符, 后段)`；没找到时后两项均为 `""` |
| `json.loads(raw)` | 解码参数 | `{}` 合法；`[]` 能解析但不能当关键字参数 |
| `d.get("type")` | 派发命令 | `answer` 取正文，`tool` 调工具，`error` 透传，未知类型报错 |
| `registry.get(name)` | 限制可调函数 | `None` 表示未知工具；不要动态查 `globals()` |
| `fn(**d.get("args", {}))` | 展开关键字参数 | `{"sku":"KB-001"}` 展开为 `sku="KB-001"`；缺必填参数抛 `TypeError` |
| `str(result)` | 生成文本观察 | `str(0)` 得 `"0"`；字典要转 JSON 用 `json.dumps(result, ensure_ascii=False)` |
| `observations.append(result)` | 让下一轮看见结果 | 每轮传原问题和累积观察；为省 token 可摘要旧结果，保留待用 SKU 和调用 ID |
| `for _ in range(max_iters):` | 限制决策次数 | 回答也算一轮；预算为 0 直接兜底 |

原题 `execute_tool(name, args, registry)` 先查白名单，再尝试调用，异常转成 `f"错误:{e}"`（EAFP）。`react_step` 只派发，主循环判断终止。线上只回传脱敏的可纠正错误；查无订单是业务结果，程序缺陷应报警。

## 经典写法：把文本动作解析成命令

无原生工具接口时，在提示词约定两种动作。用带 `type` 的字典代替 Java 的 `Command` 实现类，解析时不执行。

```python
import json

def parse(text):
    text = text.strip()
    if text.startswith("ANSWER:"):
        return {"type": "answer", "text": text.removeprefix("ANSWER:").strip()}
    name, sep, raw = text.removeprefix("TOOL:").partition("ARGS:")
    if text.startswith("TOOL:") and name.strip() and sep:
        try:
            args = json.loads(raw)
        except json.JSONDecodeError:
            return {"type": "error", "text": "参数不是合法 JSON"}
        if isinstance(args, dict):
            return {"type": "tool", "name": name.strip(), "args": args}
    return {"type": "error", "text": f"无法解析:{text}"}

print(parse('TOOL: search ARGS: {"q":"ARGS: 用法"}'))
print(parse('TOOL: search ARGS: []')["type"])
```

第一条的 `q` 仍是 `ARGS: 用法`，第二条输出 `error`。不带次数限制的 `split` 会把第一条的搜索词也拆开。

## 速查：工具 Schema 与供应商协议

注册表给执行器用，声明给模型选：`spec = {"name":"check_stock", "description":"已知 SKU 时查实时库存，返回件数"}`。SDK 二选一，`messages` 从 `[{"role":"user","content":query}]` 开始，每轮追加结果再请求。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `sku: str = Field(description="商品编码，如 KB-001")` | 在 Pydantic `class StockInput(BaseModel, extra="forbid")` 声明字段 | 必填字符串，对应 `required: ["sku"]` |
| `schema = StockInput.model_json_schema()` | 导出 JSON Schema | 调用前仍用 `StockInput.model_validate(args).model_dump()` 校验参数 |
| `tools = [{**spec, "input_schema": schema}]` | Anthropic Messages 注册工具 | `client = anthropic.Anthropic()` |
| `r = client.messages.create(model=model, max_tokens=512, messages=messages, tools=tools)` | 请求 Anthropic | 遍历 `r.content` 中所有 `b.type == "tool_use"` 块，取 `b.name` 和对象 `b.input` |
| `messages.append({"role":"assistant", "content":r.content})` | 原样保留调用与文本 | 每次调用生成 `{"type":"tool_result", "tool_use_id":b.id, "content":str(result)}`；失败加 `"is_error":True` |
| `messages.append({"role":"user", "content":results})` | 紧接着回传整批结果 | `r.stop_reason == "end_turn"` 时读文本块；截断不算完成 |
| `tools = [{"type":"function", "function":{**spec, "parameters":schema}}]` | OpenAI Chat Completions 注册函数 | `client = openai.OpenAI()` |
| `r = client.chat.completions.create(model=model, messages=messages, tools=tools)` | 请求 OpenAI | `m = r.choices[0].message`；有调用时先 `messages.append(m)`，再 `for c in m.tool_calls:` |
| `json.loads(c.function.arguments)` | 解码参数，按 `c.function.name` 查表 | 每次调用追加 `{"role":"tool", "tool_call_id":c.id, "content":str(result)}` |
| `r.usage` | 逐轮累计 token | Anthropic 看 `input_tokens`、`output_tokens`；Chat Completions 看 `total_tokens` |

同轮查两件商品可并行，靠**调用 ID** 配对，不能只回「观察：12」。LangChain Agents、OpenAI Agents SDK、Claude Agent SDK 可代管循环或子 Agent，但不替业务鉴权。

## 例题：两次查询为什么需要三轮预算

输入商品名和决策轮数，先取 SKU 再查余量。机械键盘应答 `库存 12 件`，无线鼠标应答 `库存 0 件`，查无商品不查库存。只给两轮时应报 `预算耗尽`。

注入离线规则决策器，不调模型。观察保留为字典，下步动作和参数都从实际结果推导。

```python
catalog = {"机械键盘": "KB-001", "无线鼠标": "MS-002"}
stock = {"KB-001": 12, "MS-002": 0}

def lookup_product(name):
    return {"sku": catalog[name]} if name in catalog else {"error": "商品不存在"}

def check_stock(sku):
    return {"stock": stock[sku]}

tools = {f.__name__: f for f in (lookup_product, check_stock)}

def decide(query, obs):
    if not obs:
        return {"type": "tool", "name": "lookup_product", "args": {"name": query}}
    last = obs[-1]
    if "sku" in last:
        return {"type": "tool", "name": "check_stock", "args": {"sku": last["sku"]}}
    text = last["error"] if "error" in last else f"库存 {last['stock']} 件"
    return {"type": "answer", "text": text}

def run(query, decider, max_iters=3):
    obs = []
    for _ in range(max_iters):
        d = decider(query, obs)
        if d["type"] == "answer":
            return d["text"], obs
        fn = tools.get(d["name"])
        if fn is None:
            obs.append({"error": "未知工具"})
        else:
            obs.append(fn(**d["args"]))
    return "预算耗尽", obs

for item in ("机械键盘", "无线鼠标", "辣条"):
    print(item, *run(item, decide))
print(*run("机械键盘", decide, 2))
```

首尾两次都有 `[{'sku': 'KB-001'}, {'stock': 12}]`，但只有首次进入第三轮。原题 `FakeDecider` 按脚本决策，观察为字符串，只返回答案或 `未能在 max_iters 内得出答案`。

> **Python 思路**：函数能存入字典，也能直接注入。按名注册只要求对象可调用且有 `__name__`（鸭子类型），无需 Java 的 `Strategy` 接口。别用库存的真假判断查询成败，`0` 也是有效结果。

**上线边界**：从登录态取租户和用户，查订单核对归属，退款加审批和幂等键。工具文本不能授予权限。单轮可调多个工具，另限调用总数、单次超时、总时限和 token。按请求 ID 记录轮次、调用 ID、工具名、耗时、状态、用量及停止原因，不记原始订单或密钥。

## 自测

**选做 Lab**：给例题另加独立的工具次数预算，执行前扣减，回答不扣。输入 `机械键盘`，保留三轮决策：工具额度为 1 时返回 `工具额度耗尽`，观察只有 `{'sku': 'KB-001'}`；额度为 2 时仍应答 `库存 12 件`。

原题选练：`parse_action`（§32.4 文本协议）、`react_step`（§32.5 单步）、`run_agent_loop`（§32.6 终止与回传）。[原作业](./ch32_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
