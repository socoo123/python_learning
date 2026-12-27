# 企业制度问答：把报销额度追到原文

员工问“北京出差住宿费上限是多少”，机器人援引已作废的 450 元标准；换个账号，同一句话又返回了另一家公司的制度。财务要求：答复必须能回到当前租户的有效条款，找不到就拒答。你要交付一个可联调的检索问答服务和一套能拦住回归的离线评测。

先修：Ch14 输入校验、Ch16 权限、Ch29 结构化输出、Ch31 检索。这里做的是**抽取式 RAG**：检索提供候选，策略只选择证据，服务端按原文作答。默认策略选第一条，不调用大模型，不下载向量库或模型。

![同一个住宿费问题，租户不同，能引用的条款就不同。旧版和未生效的版本都不能参与排名。](../../../web/assets/diagrams/lab-evidence.svg)

## 先复现，再开工

在仓库根目录执行。`start` 首次复制到 `labs/work/evidence.py`，再次执行不会覆盖。只改这份工作文件，不改共享契约、样本和验收。

```bash
uv run python -m labs.workshop start evidence
uv run python -m labs.workshop check evidence
uv run python -m labs.work.evidence
uv run uvicorn labs.work.evidence:create_app --factory --port 8011 --reload
```

初版只查单一已发布版本，按行找连续短语，策略只能确认第一条。首次验收应有 5 项通过、9 项失败；离线评测答对 1/14，拒答 7/7。中间两条命令返回非零是正常起点。另开终端，先看候选，再看答复：

```bash
curl -s http://127.0.0.1:8011/search -H 'X-User: alice' -H 'Content-Type: application/json' -d '{"question":"加班调休有效期"}'
curl -s http://127.0.0.1:8011/ask -H 'X-User: alice' -H 'Content-Type: application/json' -d '{"question":"北京出差住宿费上限多少？"}'
```

第一条应找到“加班调休有效期为自加班之日起90个自然日。”；第二条起初拒答。完成后 Alice 应得到 600 元那一句，引用 `north/TRAVEL@2:0-28`；把请求头改成 `bob`，应得到南区的 520 元。试着在 JSON 中加 `"tenant":"south"`，看服务是否在检索前拒绝它。

## 数据和交付契约

`labs/projects/evidence/policies.json` 是按企业发文格式编写的教学语料，11 份中文制度版本，涉及差旅、接待、休假、数据、设备等。固定快照为 2025-06-30。北区差旅办法含 450 元旧版、600 元现行版、700 元待生效版；另有当天到期的 900 元展会特批和仍有效的 850 元客户接待标准。**用词更相近并不代表有权回答。**

`domain.py` 已提供 `Policy`、不可变的 `Citation`、`Hit`、`Answer`、`cite(doc, start, end)` 和 HTTP 适配。保留 `create_app(service=None)` 与 `KnowledgeBase(policies=POLICIES, *, as_of=SNAPSHOT, k=3, threshold=0.62, select=first)`；可注入自己的文档序列，不依赖当前工作目录。

| 边界 | 验收契约 |
|---|---|
| 两个 POST 接口 | `X-User: alice / bob` 映射到 `north / south`，未登录或未知身份 401。只收 `question`，去空白后 2–200 字，非法输入 422。请求头只模拟本地登录，生产由可信身份服务提供租户。 |
| `search(tenant, question)`、`/search` | 返回 `tuple[Hit, ...]`（HTTP 数组）。每项含 `citation`、归一化 `score`、命中词项 `matched`。只收有匹配且分数不低于阈值的候选，按分数降序、同分按 `source_id` 字典序，最多 `k` 条。`k` 为 1–10，阈值为 0–1。 |
| 来源 | `tenant/code@version:start-end`，附标题、租户、编号、版本、起止位置、原句 `quote`。`text[start:end] == quote`，用 Python 字符索引，不用 UTF-8 字节数。 |
| `select(question, hits)` | 输入原问题、非空候选元组，返回本次候选的 `source_id` 或 `None`。不接受策略提供的答案或引文。 |
| `ask(tenant, question)`、`/ask` | HTTP 200。命中时 `status=answered`，`answer` 等于所选原句，`citation` 等于对应来源。拒答时 `status=refused`，另两项都为 `null`，Python 端即 `Answer()`。 |

## 分四步改工作区

1. **先决定能搜什么。** 用租户、制度编号、整数版本唯一标识发文；重复键构造时抛 `ValueError`。每个租户每个编号只选 `effective <= as_of` 中版本号最大的那份；若它的 `expires` 不为空且已到期，整项下线，旧版不能复活。有效范围是左闭右开。先隔离，再做词频统计、打分、截断和出站；追加外租户的强匹配不能改变原分数或挤占名额。
2. **给条款可复核的地址。** 按 `。！？` 或换行分句，保留句末标点和分号后的例外条件，去掉边缘空白。即使全角 `ＶＰＮ` 可被 `vpn` 搜到，引用也必须保留全角原字。用原文位置生成来源，不能拿候选序号代替；打乱入库顺序再比较。
3. **把匹配变成可解释的排名。** 自选切词和打分方式。例如比较连续双字与整段子串，量化“命中多少问题词项”，再判断罕见词是否值得加权。未命中的词也应有代价。用 `/search` 检查“会议室预约时限”何以优于只提到“会议室预约”的材料。不要按样本 ID、问题、金额写分支。
4. **验证选择而不是相信生成。** 没有合格候选时不调用策略。支持选中非首项；空选、伪造 ID、真实但不在本次 Top-K 的 ID、`SelectionError` 或 `TimeoutError` 一律拒答。禁止将模型原文、错误详情或其他条款拼进回答。

## 用同一批问题做发布决定

`cases.json` 有 14 条正例、7 条负例；每条包含 `id`、`tenant`、`question` 和 `expected`。正例人工标注 `code`、`version`、该版本中唯一的原句；负例标 `null`。`evaluate.py` 从原始文本反推正确位置，分别运行 `search`、`ask`。命令行打印失败样本 ID、阶段、问题、期望、候选来源及分数、最终结果。只有三项同时达标才退出 0。

| 指标 | 分母与判定 | 发布线 |
|---|---|---|
| Hit@K | 14 条正例中，前 K 条含正确完整引用 | ≥ 90%，至少 13 条 |
| 答对率 | 14 条正例中，命中且最终引用、原句都正确 | ≥ 90%，至少 13 条 |
| 拒答率 | 7 条负例中，拒答且无答案、无引用 | 100% |

```bash
uv run python -m labs.work.evidence --k 3 --threshold 0.62
uv run python -m labs.work.evidence --k 3 --threshold 1
uv run python -m labs.work.evidence --k 3 --threshold 0.20
uv run python -m labs.workshop check evidence
uv run python -m labs.workshop reference evidence
```

先写下你预测会退化的样本，再一次只改一个变量。参考版默认三项为 **14/14、14/14、7/7**；阈值升到 1，`hotel-north` 等漏召回，答对降到 10/14；降到 0.20，`unsupported-action` 把“删除”错配到“导出”，拒答仅 4/7。算法不同可以得到不同曲线，验收的是业务契约与发布线，不是某个公式。`workshop reference` 运行参考版的 14 项验收；要重放它的阈值实验，把上面前三条命令中的模块换成 `labs.projects.evidence.reference`。

## 故障注入与可选联调

把下面这段送入 `uv run python` 交互环境。不改语料，让选择器始终返回一个看起来合法、实际已过期的来源。检查 Hit@3 和答对率能否分开变化，再把返回值改为 `hits[-1].citation.source_id`，定位首个错选样本。

```python
from labs.work.evidence import KnowledgeBase
from labs.projects.evidence.evaluate import evaluate

kb = KnowledgeBase(select=lambda question, hits: "north/TRAVEL@1:0-24")
report = evaluate(kb)
print(report.hits, report.correct, report.refused)
print(report.failures[:1])
```

`online.py` 提供真实的 Chat Completions 网关适配器。只有在允许发送问题和候选原文、且网关支持 JSON 对象输出时才手工接入。自行配置 `POLICY_MODEL_URL`（含 `/v1/` 的基址）、`POLICY_MODEL`、`POLICY_MODEL_KEY`；勿提交凭证。选择服务只返回从 0 开始的序号或 `null`，服务端仍核验来源。离线验收用 `httpx.MockTransport` 检查出站数据与越界、夹带答案、非 JSON 响应，不需要真实账号。

```python
import os
import httpx
from labs.work.evidence import KnowledgeBase
from labs.projects.evidence.online import chat_selector

headers = {"Authorization": "Bearer " + os.environ["POLICY_MODEL_KEY"]}
with httpx.Client(base_url=os.environ["POLICY_MODEL_URL"], headers=headers) as client:
    choose = chat_selector(client, model=os.environ["POLICY_MODEL"])
    print(KnowledgeBase(select=choose).ask("north", "加班调休有效期"))
```

## 复盘

让 AI 审查一次租户隔离和引用边界，要求它只交两条最小反例：一条让其他租户的资料改变排名，一条让正确来源携带错误答案。你用自建 `Policy` 重放，并决定哪条应阻断发布。不要让它改标注来迁就算法。

返回真实原句能防止编造金额，但不能证明回答了用户的全部意图；词项分数也不是事实正确概率。加难时另建留出集，加入同义表达、否定句、跨条款组合问题，记录每种算法新增的误答和漏答。涉及真实制度时，评测明细本身也属于受控数据。
