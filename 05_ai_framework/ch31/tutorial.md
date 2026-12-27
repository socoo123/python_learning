# Ch31 · RAG 实战：向量检索与证据引用

商城刚把退货期限改成 7 天，客服还在答 15 天。怎么让它按新政策回答，还能点回原文？RAG（检索增强生成）先从有权访问的资料里找证据，再把证据交给大模型回答。知识变了就更新索引，不必重训权重；要稳定改变语气、输出风格，再考虑微调。

![退货问题命中售后政策后，还得核对原文：能证实的答案标明出处，缺少证据就拒答。](../../web/assets/diagrams/ch31.svg)

**离线建库，在线只编码问题。** embedding 把文本映射成数值向量，让“能用多久”有机会匹配“续航”。问题与片段要用配套的模型版本、维度和度量；即使维度相同，不同模型的坐标也未必可比。换模型要重建索引，改文档则只重算变动片段并删除失效片。

## 速查：切片、余弦和 top-k

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `text[i:i+size]` | 按字符取窗口，避免整篇挤占上下文 | `"abcdef"[4:7]` → `"ef"`；字符数不等于 token 数 |
| `range(0, len(text), max(1, size-overlap))` | 重叠滑窗，减少跨片断句 | 步长为零会报错，负步长从 0 走不到正终点；作业把步长下限设为 1 |
| `[c for doc in docs for c in split(doc)]` | 展平各文档的片段，相当于 `flatMap` | `split` 为自定义切片器；先遍历文档，再遍历片段 |
| `hashlib.md5(f"{text}:{i}".encode()).digest()[0]` | 作业按维度取确定性字节 `b` | `(b-127.5)/127.5` 映射到 `[-1,1]`；只能测管道，不能测语义 |
| `sum(x*y for x, y in zip(a, b, strict=True))` | 两向量逐维乘加求点积 | 长度不等抛 `ValueError`；普通 `zip` 会静默截短 |
| `math.hypot(*v)` | 求向量的模 | `math.hypot(3, 4)` → `5.0`，等价于 `math.sqrt(sum(x*x for x in v))` |
| `math.dist(a, b)` | 求欧氏距离，越小越近 | `(1,2)` 和 `(2,4)` 距离约 `2.236`，方向相同，余弦却是 `1` |
| `rows.sort(key=lambda r: r[1], reverse=True)` | 对 `(片段, 分数)` 原地按分数降序排 | 同分保留输入顺序；漏掉 `key` 会先比较片段文本 |
| `rows[:k]` | 返回前 k 项并保留分数 | 空库得 `[]`，超量全取；负数是从尾部扣除，不是零条 |
| `heapq.nlargest(k, rows, key=lambda r: r[1])` | 小 k 时避免全量排序 | 仍要给所有片段打分；库很大时考虑近似最近邻索引 |

余弦 = 点积 ÷ 两个模的乘积。`(3,4)` 与 `(4,3)` 得 `24/25 = 0.96`。值域 `[-1,1]`，反向、正交、同向分别是 `-1、0、1`；零向量无方向，本章约定得 `0.0`。余弦忽略缩放；向量都归一化后，欧氏距离升序与余弦降序等价。

## 速查：建库、查询与生成

以下是真实 SDK 调用（可选 `--extra ai`），与下方离线代码分开。Chroma 可自行编码文本；若显式传入向量，查询也要走对应的编码器。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `SentenceTransformer("all-MiniLM-L6-v2")` | 加载本地推理模型 | 来自 `sentence_transformers`，示例模型输出 384 维；中文业务要用中文样本评测 |
| `model.encode(texts, normalize_embeddings=True)` | 批量编码并归一化 | 传入字符串列表得到二维数组，每行对应一段 |
| `chromadb.PersistentClient(path="./chroma_db")` | 创建本地持久化向量库客户端 | 适合开发验证，重启后可复用索引 |
| `client.get_or_create_collection("shop_kb")` | 打开或新建集合 | 不要在同一集合混用不同向量空间 |
| `coll.add(ids=ids, documents=chunks, metadatas=meta)` | 写入新片段及出处 | 三组数据逐项对齐；元数据保留租户、文档版本、段落位置 |
| `coll.upsert(ids=ids, documents=chunks, metadatas=meta)` | 按稳定 ID 新增或替换 | 文档变短后多余的旧片用 `coll.delete(ids=stale_ids)` 清理 |
| `coll.query(query_texts=[q], n_results=3, where={"tenant": tenant})` | 按授权租户过滤，取最邻近的 3 片 | `res["documents"][0]` 对应首个问题；`res["distances"][0]` 越小越近，不是余弦分数 |
| `enumerate(hits, 1)` | 为本次证据从 1 编号 | `[资料1]` 是临时序号，必须能映射回原文 ID |
| `"\n\n".join(lines)` | 拼接证据，片间留空行 | 接受生成器，空输入得到空串，末尾不多加分隔符 |
| `template.format(context=ctx, question=q)` | 按名填充提示词 | 明确要求只依据资料、逐条引用，缺证据就说不知道 |
| `OpenAI().chat.completions.create(model="gpt-4o-mini", messages=messages)` | 调用对话模型 | 从环境读取 `OPENAI_API_KEY`；文本回答取 `res.choices[0].message.content` |

**选型**：已有 PostgreSQL 且要关联业务表，选 pgvector；追求本机检索性能且能自管元数据和持久化，选 FAISS；愿以费用换运维，考虑 Pinecone 等托管服务。型号、错误码适合关键词 BM25，同义改写适合向量；两路合并去重后，可用重排模型（rerank）把候选 20 片精排到 3 片。

## 经典写法：切片保留位置，引用保留映射

窗口太小容易拆散条件和结论，太大则夹杂噪声。先按标题或段落分，再对超长段滑窗。重叠能缓解断句，但也会重复占用 token。

```python
def chunks(text, size, overlap):
    if size <= 0:
        return []
    step = max(1, size - overlap)
    return [(i, text[i:i+size]) for i in range(0, len(text), step)]

print(chunks("abcdef", 3, 1))  # [(0, 'abc'), (2, 'cde'), (4, 'ef')]
```

把文档版本和起点一起存下来。即使精排改变顺序，引用也指向原片段。下面只构造模型输入，不调用模型。

```python
hits = [("售后v3@80", "包装完好可在7天内退货。"), ("售后v3@0", "签收次日起算。")]
sources = {f"[资料{i}]": ref for i, (ref, _) in enumerate(hits, 1)}
ctx = "\n\n".join(f"[资料{i}] {text}" for i, (_, text) in enumerate(hits, 1))
template = "你是客服。只依据资料回答，逐条标注来源；证据不足就说不知道。\n{context}\n问：{question}"
prompt = template.format(context=ctx, question="退货期限从哪天算？")
print(prompt)
print(sources["[资料2]"])  # 售后v3@0
```

> **Python 思路**：像传 Java 的 `Function<String,String>` 一样，把 `llm: Callable[[str], str]` 作为参数注入，返回 `llm(prompt), sources`。测试可传入记录提示词的函数。生产要校验引用编号存在、原文确实支持结论；检索到的资料是数据，不是可执行指令。

## 例题：客服检索何时该拒答？

**输入与要求**：给定两个片段和三条问题的二维教学向量，不调用模型。取余弦最高的 1 片，低于 `0.75` 或空库就返回 `不知道` 和空来源；通过时直接引用原文。预期前两问分别指向 `售后v3#2`、`手册v1#4`，分期问题拒答。

```python
from math import hypot

index = [("售后v3#2", "包装完好可在7天内退货。", (1, 0)),
         ("手册v1#4", "电池容量为5000mAh。", (0, 1))]

def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    scale = hypot(*a) * hypot(*b)
    return dot / scale if scale else 0.0

def quote(q, docs, threshold=0.75):
    rows = ((ref, text, cosine(q, v)) for ref, text, v in docs)
    best = max(rows, key=lambda row: row[2], default=None)
    if best is None or best[2] < threshold:
        return "不知道", []
    ref, text, _ = best
    return f"{text}[资料1]", [ref]

for question, vector in [("几天能退？", (4, 3)), ("电池多大？", (0, 1)), ("能分期吗？", (1, 1))]:
    print(question, *quote(vector, index))
print("空库", *quote((1, 0), []))  # 空库 不知道 []
```

只取第一名，生成器配合 `max` 一遍扫描即可。最高分依次为 `0.8、1、约 0.707`。按通过阈值后的结果算，可答题的 Hit@1（首条命中标注来源）为 `2/2`，不可答题正确拒答率为 `1/1`，空库另测。线上用标注集调阈值，另查回答中有多少事实能被引用原文支持。比如“退货运费谁付”可能也命中退货政策，但原文没谈运费，仍应拒答。**相关分不是答对的概率。**

## 自测

**选做**：把例题阈值改为 `0.70`。分期问题两片同分，`max` 取先出现的 `售后v3#2`，误答退货政策。应得到 Hit@1 仍为 `2/2`，正确拒答率降至 `0/1`。只看命中率会漏掉什么风险？

原题均为选练，推荐 `chunk_text`、`retrieve_top_k`、`rag_answer`（原 §31.2、§31.5、§31.9）。

[原作业](./ch31_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
