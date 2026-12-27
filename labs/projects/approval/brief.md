# 事故助手：跨进程恢复审批，只建一张工单

08:15，结算接口五分钟内有 600 次请求失败。助手刚建议建 P1 工单，值班服务就重启了。两位同事分别点了批准和驳回，还有一次批准因客户端超时被重发。你要让助手查证据、交给人决策，并保证最终工单簿与审批结果一致。和 `labs/agent.py` 的只读查询不同，这里的一次批准真的会写入本机 SQLite。

先修：Ch14 输入模型、Ch19 事务、Ch20 接口测试、Ch32 工具调用。需要快速补课时看订单导读第 03、05、06 节。全程使用离线告警和可替换的策略函数，不需要 API Key。

![提案不是工单。审批通过后才写工单，重放同一审批只返回原回执。](../../../web/assets/diagrams/lab-approval.svg)

## 先接手一个能用的版本

在仓库根目录执行：

```bash
uv run python -m labs.workshop start approval
uv run python -m labs.workshop check approval
uv run uvicorn labs.work.approval:create_app --factory --host 127.0.0.1 --port 8013
```

`start` 只在首次复制。只改 `labs/work/approval.py`，不要改验收或共享模块。初版应过 6/14：它固定查两个工具，再请模型拟单；进程锁保护内存中的交接记录，已建工单则在 `labs/work/approval.sqlite3`。服务重启会丢什么？先用下面的请求验证你的判断。

另开终端运行 `uv run python`，分段粘贴。`X-User` 只模拟本机登录后的身份，不能拿来做生产认证。

```python
import httpx
c = httpx.Client(base_url="http://127.0.0.1:8013", trust_env=False)
alice, lin = {"X-User": "alice"}, {"X-User": "lin"}
r = c.post("/runs", headers=alice, json={"incident_id": "INC-431"}).raise_for_status().json()
url = "/runs/" + r["id"]
print(r["status"], r["observations"], r["proposal"])
print(c.get("/tickets", headers=lin).json())
```

应看到 `pending`，工单簿中还没有这次调查。先核对失败量、发布时间、标题和等级。发布与故障时间接近，不等于找到了根因。**确认后**再执行下一段；若不同意，用 `reject`，不要替审批人自动点批准。

```python
body = {"decision": "approve", "proposal": r["proposal"]}
print(c.post(url + "/review", headers=alice, json=body).status_code)
print(c.post(url + "/review", headers=lin, json=body).json())
print(c.get("/tickets", headers=lin).json())
```

Alice 自批应是 403；Lin 批准后得到 `created` 和 `ticket_id`。保留 Python 终端，停止并重启服务，执行 `print(c.get(url, headers=lin).status_code)`。初版返回 404，但 `GET /tickets` 仍有工单。修好后再做一次，把重启点移到批准之前，直接用原提案审批；不要重新发起调查。

## 交付协议

`create_app(db_path: Path, *, decide=offline_decide, max_steps=4)` 返回 FastAPI 应用；省略路径用上面的本地库。`labs/projects/approval/desk.py` 提供身份依赖、提案与快照模型、工单表和写入函数。申请者是 `alice`、`bob`，审批者是 `lin`、`mei`。未知身份 401，角色不符 403，正文形状不合法 422。

| 请求 | 验收条件 |
|---|---|
| `POST /runs` | 申请者只传 `incident_id`；未知事件 404。每次产生新调查，201 返回 `pending` 或 `failed`，此时工单增量必须是零。 |
| `GET /runs/{id}` | 仅本人和审批者能看；其他申请者和不存在都返回 404。重启后仍能读到同一证据、提案和结果。 |
| `POST /runs/{id}/review` | 审批者交回 `decision` 和完整 `proposal`。批准变 `created`，驳回变 `rejected`；200 返回原调查及审批人、工单号，驳回无工单。 |
| 重发审批 | 同一审批人、同一提案、同一决定返回原 200 回执；换人、反悔、换提案或篡改合法字段一律 409。不能通过重放绕过比对。 |
| `GET /tickets` | 仅审批者能查。每条含 `id`、`run_id`、`incident_id`、标题、等级、申请人和审批人。一次调查最多一条；不是同一事故终身只能一条。 |

### 模型只交下一步动作

`tools.py` 用 `incidents.json` 重放分钟统计和发布记录。`decide(incident, observations)` 接收告警和按执行顺序排列的只读观察值元组，返回一段 JSON 文本。第一轮的元组为空。每轮只能选择下列之一：

| JSON 示例 | 程序必须控制的边界 |
|---|---|
| `{"tool":"errors","minutes":2}` | 窗口是 1–5 的严格整数，不接受 `true` 或 `"2"`。只统计本服务、告警前开后闭区间内的请求。 |
| `{"tool":"release"}` | 无参数。取截至告警时本服务最后一次发布，不取事后补丁。 |
| `{"tool":"propose_ticket","title":"排查结算超时","priority":"P2"}` | 只准 P1/P2，标题 1–80 字、非纯空白且不换行。两类证据都到手才允许提案。 |

所有动作禁止多余字段。`create_ticket` 只能出现在服务端生成的待审提案里，不能作为模型指令。默认策略查 5 分钟，失败率至少 10% 建议 P1。核对 `INC-431` 为 600/5000、v3.18.0，最后两分钟为 470/1900；`INC-432` 应为 50/5000、v2.6.1、P2。注意样本里混有其他服务和告警之后的发布。

## 分三次交付

1. **把固定脚本变成决策循环。** 改 `investigate`：先验证动作，再调用白名单工具，按执行顺序把观察值交回策略。用 `test_injected_strategy_controls_order_window_and_draft` 调试“先发布、后两分钟指标”。每次策略调用消耗一步，包括提案；预算为零时不能调用策略。失败保留已有证据，`proposal` 为空，`error` 分别用 `invalid_action`、`missing_evidence`、`decision_error`、`step_limit` 表示非法动作、缺证据、策略抛出 `DecisionError` 和预算耗尽。不要回显原始错误。
2. **把交接点移出进程。** 替换 `create_app` 里的字典和进程锁，自己设计调查表及读写方式。201 前保存调查快照，包括失败记录。恢复时不得再调用模型，不能重新算提案 ID。保留身份检查和整份提案比对；同一事故重开调查也不能沿用旧批准。
3. **让批准和落账成为一次提交。** 先写出两个实例同时看到 `pending` 的执行顺序，再决定数据库在哪一步裁决。`write_ticket` 接收已有连接，工单簿有 `run_id` 唯一约束。想清楚：只靠唯一约束为什么还不能保证两个请求拿到同一份回执？审批、驳回和重放都要处理。模型调用不能占着写事务。

> Python 提示：`Literal` 在普通函数里不会自动做参数校验。用 Pydantic 的严格模型解析不可信 JSON；拿到类型正确的提案之后，仍要另查证据和权限。`with db` 管提交与回滚，不负责关闭连接。

## 故障演练与验收

- **审批错单**：在批准前，把 `body` 中的 `proposal` 换成 `r["proposal"] | {"priority": "P2"}`。原单是 P1，应返回 409，原提案仍可审批。这里改的是请求副本，别覆盖 `r`。
- **实例并发**：`concurrent` 用例让两个应用共用同一文件，在线程屏障后提交相同审批。两次 200、同一个工单号，表中只有一行。第二轮让 Lin 批准、Mei 驳回，应有一个 200、一个 409。谁先提交不确定，但账本必须与胜出的决定一致。
- **写了一半才失败**：`insert_failure` 在临时库给 `tickets` 装 `AFTER INSERT` 故障触发器。观察 503、调查仍 `pending`、账本零行；移除触发器后用原请求重试成功。不要拿自己的联调库做破坏性演练。

```bash
uv run pytest labs/projects/approval --lab-work -k 'restart or concurrent or insert_failure'
uv run python -m labs.workshop check approval
uv run python -m labs.workshop reference approval
```

## 复盘

验收目标是 14/14。请 AI 只审两条交错：批准与驳回同时到达、数据库已提交但 HTTP 回包丢失。要求它指出每一步读到的状态、事务边界和重试结果，再对照 `reference.py`，不要接受“有锁所以安全”。

这里恢复的是**调查已提交后的人工等待点**，不恢复执行到一半的模型调用。快照与工单在同一个 SQLite 文件中，适合本机低并发；若把工单簿换成远程服务，这个事务就管不到对方了。可选加难：设计待投递记录和下游幂等键，模拟对方已建单但调用方超时，说明怎样对账。
