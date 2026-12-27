# Ch30 · LangChain 基础：用 LCEL 串联 Runnable

商城每天要分流几千条评论，客服还要接住顾客的追问“那它还剩多少件？”前者可以并发，后者必须读到同一会话的上一轮。LangChain 的表达式语言 LCEL 让你把提示模板、模型和解析器拼成一条可复用的处理链，再按业务选择执行方式。

只调一次模型、想直接查看厂商请求和错误时，优先用 SDK。做 RAG、Agent 中的多步处理，或要反复换模板、换模型、统一批量与流式接口时，LCEL 能少写不少衔接代码。长期维护还要考虑框架升级和跨层排错的成本。

## 先看每一步收到什么

![同一个提示对象可直接交给聊天模型；若下一步是只接收字符串的函数，先用 to_string() 取出“商城：有货吗”。](../../web/assets/diagrams/ch30.svg)

两条路径选其一。`prompt | model | parser` 声明的是处理顺序，还没有发请求。与 Java 的无参 `Runnable.run()` 不同，LangChain 的 `Runnable` 有输入和输出；组合得到的 `RunnableSequence` 也是 Runnable，可以继续接下一步。

## 速查：模板、数据适配与组链

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `PromptTemplate.from_template("{shop}：{q}")` | 创建按名字填值的文本模板 | 传入字典的键要对应 `shop` 和 `q` |
| `p.invoke({"shop": "商城", "q": "有货吗"})` | 在链中渲染模板 | 上面的文本模板返回 `StringPromptValue`，不是 `str` |
| `value.to_string()` | 提取提示正文给纯文本函数 | 得到 `商城：有货吗`；`f"{value}"` 可能带对象字段名 |
| `p.format(shop="商城", q="有货吗")` | 不组链，直接生成字符串 | 传关键字参数，不用再调 `to_string()` |
| `ChatPromptTemplate.from_messages(parts)` | 分开系统指令、历史和当前问题 | `("system", "你是客服")` 与 `("human", "{q}")` 是不同角色 |
| `MessagesPlaceholder("history")` | 在聊天模板的指定位置插入消息列表 | 无历史传 `[]`；用 `value.to_messages()` 取渲染后的消息 |
| `RunnableLambda(fn)` | 把普通函数包装成可独立执行的步骤 | `RunnableLambda(str.upper).invoke("ok")` → `OK` |
| `a \| b` | 通过 `__or__` / `__ror__` 重载运算符串联步骤 | `a.pipe(b)` 也能组链；前一步的输出就是后一步的输入 |
| `ChatAnthropic(model=model_id)` | 接入能直接读取提示对象的聊天模型 | 另装 `langchain-anthropic`，密钥放环境变量 `ANTHROPIC_API_KEY`；换 `ChatOpenAI` 也不必先转文本 |
| `StrOutputParser()` | 从模型回复中提取文本，或透传字符串 | 不会把 JSON 字符串校验成业务对象 |

> **Python 思路**：两个普通函数不能直接写 `f | g`，但 `prompt | fn` 中的 Runnable 会自动包装普通函数。能拼起来不代表类型匹配：`prompt | str.upper` 仍会把提示对象交给只认字符串的方法。

## 速查：单条、批量、流式与历史

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `chain.invoke(row)` | 执行一条输入，拿最终结果 | `row` 是模板变量字典；异步用 `await chain.ainvoke(row)` |
| `chain.batch(rows, config={"max_concurrency": 4})` | 限制并发，批处理独立输入 | 默认实现用线程池，结果按输入顺序排列，空列表返回 `[]`；不保证合成一次模型请求 |
| `chain.batch(rows, return_exceptions=True)` | 一条失败时仍可核对其余结果 | 失败位置得到异常对象；默认会抛出异常 |
| `chain.stream(row)` | 逐块消费一条回答 | `for chunk in chain.stream(row)`；异步用 `async for` 配合 `chain.astream(row)` |
| `model.with_retry(stop_after_attempt=3)` | 对可能暂时失败的步骤最多尝试三次 | 只包需要重试的步骤，别把写订单也重放 |
| `chain.invoke(row, config={"callbacks": [handler]})` | 用回调观察各步执行与错误 | 记录耗时和调用标识，避免原样记录私密对话 |
| `"".join(lines)` | 将历史字典渲染给文本模板的 `{history}` | `user`、`assistant` 分别生成 `用户:有货吗\n`、`客服:有的\n`；空历史得 `""` |
| `RunnableWithMessageHistory(chain, get_history)` | 按会话加载并追加消息 | 默认从 `config={"configurable": {"session_id": sid}}` 取会话键；字典输入还需指定 `input_messages_key` 和 `history_messages_key` |

## 经典写法：一条评论链，三种执行方式

以下示例只用 `langchain-core==1.4.9`（项目的 `--extra handbook`），离线运行。这里用关键词规则分流，不调用模型。Python 生成器每次 `yield` 交出一块文本，便于看清整条结果与流式分块的差别。

```python
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langchain_core.runnables import RunnableLambda

def route(text):
    yield "售后" if "损坏" in text else "综合"
    yield "队列"

prompt = PromptTemplate.from_template("评论：{review}")
to_text = RunnableLambda(lambda value: value.to_string())
chain = prompt | to_text | RunnableLambda(route) | StrOutputParser()
rows = [{"review": r} for r in ("外壳损坏", "送货很快")]
print(chain.invoke(rows[0]))                         # 售后队列
print(chain.batch(rows, config={"max_concurrency": 2}))  # ['售后队列', '综合队列']
print(list(chain.stream(rows[0])))                   # ['售后', '队列']
```

`batch` 像并发提交一组 `CompletableFuture` 后按提交顺序收结果。`stream` 则关注一条结果何时可见。这里用 `list` 展示分块；网页应边迭代边发送。若在模型后接一个必须拿到全文的普通函数，调用 `stream` 也要等它收齐上游内容。

## 例题：同号工单的客服追问不能串话

输入为用户、工单和问题。`查 A` 指定货号，`还剩多少` 沿用最近指定的货号。甲、乙各有一张 7 号工单：甲查 A，乙追问，乙查 B，甲再追问。预期依次为 **A 余 0 件、请先报货号、B 余 3 件、A 余 0 件**。零库存不能当成查无商品。

普通模型调用不会自动记住上次请求。让服务端按租户、用户、工单取出最近三轮，把历史插在当前问题之前。用本地库存表和倒序查找验证上下文是否正确；只在调用成功后写回新的一问一答。

```python
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables import RunnableLambda

stock = {"A": 0, "B": 3}

def lookup(value):
    for msg in reversed(value.to_messages()):
        if msg.type == "human" and msg.content.startswith("查 "):
            code = msg.content[2:]
            return f"{code} 余 {stock[code]} 件" if code in stock else "无此商品"
    return "请先报货号"

prompt = ChatPromptTemplate.from_messages([MessagesPlaceholder("history"), ("human", "{q}")])
chain = prompt | RunnableLambda(lookup)

def turn(history, question):
    answer = chain.invoke({"history": history, "q": question})
    return answer, [*history[-4:], HumanMessage(question), AIMessage(answer)]

sessions = {}
for user, ticket, q in [("甲", 7, "查 A"), ("乙", 7, "还剩多少"), ("乙", 7, "查 B"), ("甲", 7, "还剩多少")]:
    key = ("商城", user, ticket)
    answer, sessions[key] = turn(sessions.get(key, []), q)
    print(user, answer)
```

`*history[-4:]` 把旧列表最后两轮的四条消息展开到新列表，加上本轮正好三轮，不改调用方的列表。别把 `history=[]` 写成函数默认参数再原地追加，默认列表会被多次调用共享。长对话还要按 token 预算裁剪或摘要。线上用已鉴权的身份构造会话键，同一会话的读、答、写要串行，不能混进评论批处理。

## 自测

**选做 Lab**：把窗口改成两轮。清空会话，甲在 7 号工单发 `查 A` 后连续三次问 `还剩多少`。前两次追问应答 `A 余 0 件`，第三次应答 `请先报货号`，最终历史应有 4 条消息。

原题均为选练：`build_chain`（§30.4）、`batch_run`（§30.6）、`chat_once`（§30.8）。[原作业](./ch30_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
