# 物流乱序回调：签收的快递怎么又在路上？

A100 分成两个包裹。周一 10:02 收到 P1 的签收回调，10:03 又补来一条 09:45 的运输记录。旧服务按到达顺序覆盖，客服 Agent 立刻把正确答案改错。你要修复事实来源，而不是改 Prompt。

先修：Ch03 迭代、Ch14 输入模型、Ch19 事务、Ch20 测试、Ch32 工具调用。已有的 8 节订单导读可以按需翻阅，不是前置作业。

![回调到达的先后不决定包裹状态。版本 4 已签收，迟到的版本 3 只能记入历史。](../../../web/assets/diagrams/lab-shipping.svg)
## 先复现，再接需求

```bash
uv run python -m labs.workshop start shipping
uv run python -m labs.workshop check shipping
```

只改 `labs/work/shipping.py`。初版是可用的单进程内存服务，从 `create_app(db_path)` 装配。正常查询和权限检查应当通过，历史重放、冲突和跨实例一致性会失败。先选一个红灯解释错误，不要以所有用例同时通过作为第一步。

`labs/projects/shipping/contract.py` 已给出模型、包裹清单和授权，复用 `labs/api.py` 的工单接口。请保留 `receive(event)` 与 `snapshots(order_id)` 这两个接口，替换它们背后的数据结构。**不能改测试或把授权交给模型。**

## 交付契约

`POST /carrier/events` 发送 JSON，头 `X-Carrier: demo` 仅供本机。Alice 的 A100 有 P1、P2，Bob 的 B200 有 P3。每个包裹独立编号，`seq` 是正整数版本，可跳号；状态仅有 `packed`、`shipped`、`delivered`。

```json
{"event_id":"ev-1","order_id":"A100","package_id":"P1","seq":4,"status":"delivered"}
```

| 现象 | 期望结果 | 验收理由 |
|---|---|---|
| 同一事件第一次到达且是最新版本 | 200，`{"result":"accepted"}` | 以包裹为粒度前进 |
| 内容完全相同的事件再次送达 | 200，`duplicate` | 后来收到新版本也不影响旧 ID 去重 |
| 第一次见到的低版本快照 | 200，`stale` | 记录，但不回滚；再次收到是 `duplicate` |
| 同一事件 ID 被改写，或同包裹同版本出现不同 ID | 409 | 冲突不得覆盖，也不得被当成成功重试 |
| 还缺任意一个包裹，或非本人订单 | `handoff` | 不能用一件快递推断整单 |
| 高版本修正了错误的签收状态 | 以高版本为准 | 按版本取最新，不给状态强排大小 |

## 联调：让错误先发生

在一个终端启动你自己的版本；另开终端发请求。演示库在 `labs/projects/shipping/shipping.sqlite3`，重跑注意沿用原事件 ID 的含义。

```bash
uv run uvicorn labs.work.shipping:create_app --factory --port 8000
```

```bash
push_event() {
  curl -sS http://127.0.0.1:8000/carrier/events -H 'X-Carrier: demo' \
    -H 'Content-Type: application/json' \
    -d "{\"event_id\":\"$1\",\"order_id\":\"A100\",\"package_id\":\"$2\",\"seq\":$3,\"status\":\"$4\"}"
  echo
}
push_event ev-1 P1 4 delivered
push_event ev-2 P2 1 shipped
push_event ev-late P1 2 packed
uv run python -m labs.demo --http --key split-01
```

初版会答“已签收 0 件”。修好后应是**已签收 1、运输中 1、待发货 0**。再停掉进程并重启，不发送新事件，直接重新查询。哪个状态保存在工单库、哪个取自你的新表？

## 分三次交付

1. **先解决乱序**：画出事件 ID、包裹版本、最新视图的关系。做出一个顺序无关的投影；证明 P2 的第 1 版和 P1 的第 4 版不会互相覆盖。
2. **再解决重放**：使用传入的 `db_path`，用数据库约束定义冲突的两个维度。让同一事件被两个实例同时接收，结果只能是一次 `accepted` 加一次 `duplicate`。解释为什么进程锁不够。
3. **最后量化取舍**：保留所有事件重算最新状态，还是写入时维护快照？向 AI 索要两种 SQL 和各自故障窗口。用 `EXPLAIN QUERY PLAN` 看你的查询，再决定何时需要第二张表。

## 复盘

验收文件是 `labs/projects/shipping/test_acceptance.py`。做完再执行 `uv run python -m labs.workshop reference shipping` 对照 `reference.py`。参考版把迟到事件也写进同一张账本，使用唯一约束避免双写，再按包裹取最高版本。它把复杂度留给查询；读多写少时可以考虑同事务维护投影。测试没有证明生产吞吐量或回调签名校验能力。
