window.PYDemo = {
  id: "agent-budget", title: "两次查工具，三轮决策", height: 274,
  first: "def run(query, decider", last: "return \"预算耗尽\"",
  steps: [
    ["obs = []", "用三轮预算查机械键盘", "每进入一次 for 循环就花一轮决策。工具调用得到的是观察值，不是最终答复。", [3, 0, "—", "—", "等待第一轮"]],
    [["d = decider", "fn = tools.get"], "第 1 轮：只有商品名", "obs 为空，decide 选择 lookup_product。执行器先在注册表里取出函数。", [3, 1, "—", "—", "调用 lookup_product"]],
    ["obs.append(fn", "追加第一个观察", "查到机械键盘的 SKU 是 KB-001，还不知道库存。调用工具本身不再消耗一轮决策。", [3, 1, "KB-001", "—", "已有 SKU，仍未回答"]],
    [["d = decider", "obs.append(fn"], "第 2 轮：用 SKU 查库存", "decide 读到上一条观察里的 sku，选择 check_stock。12 已经写入历史，尚未返回给用户。", [3, 2, "KB-001", "12", "库存入列，等待回答"]],
    [["if d[\"type\"]", "return d[\"text\"]"], "第 3 轮：不再调工具", "决策器看到库存 12，生成 answer。两次工具调用，加上一次生成最终回答。", [3, 3, "KB-001", "12", "回答：库存 12 件"]],
    [["for _ in range", "obs.append(fn"], "对照：同一问题只有两轮预算", "重新发起查询，前两轮依然得到相同的 SKU 和库存。区别在于没有第三次决策机会。", [2, 2, "KB-001", "12", "两轮已用完"]],
    ["return \"预算耗尽\"", "有证据，仍然未完成", "循环正常结束，返回“预算耗尽”和两条观察记录。不能把第二次工具结果当成已经回答。", [2, 2, "KB-001", "12", "预算耗尽 · 未回答"]],
    ["return d[\"text\"]", "换成无线鼠标，0 也要回答", "同样走三轮。stock 字段存在，值 0 是有效结果，不能用真值判断来决定是否完成。", [3, 3, "MS-002", "0", "回答：库存 0 件"]],
  ],
  draw({ text, tile, move, shape }) {
    const counter = text(240, 18, "", "key");
    const names = ["查商品", "查库存", "做答复"];
    const stages = names.map((s, i) => tile(12 + i * 156, 43, 144, `第 ${i + 1} 轮`, s));
    const marker = shape("path", { d: "M0 0h118", class: "pointer moving" });
    text(12, 132, "obs · 已经写入的观察", "note");
    const product = tile(12, 153, 220, "—");
    const stock = tile(248, 153, 220, "—");
    shape("path", { d: "M12 205H468", class: "guide" });
    const result = tile(12, 221, 456, "");
    return (i, [budget, used, sku, count, action]) => {
      counter.textContent = `${sku === "MS-002" ? "无线鼠标" : "机械键盘"}　·　已用 ${used} / ${budget} 轮`;
      stages.forEach((node, j) => node.set(`第 ${j + 1} 轮`, j >= budget ? "warn" : j + 1 === used ? "active" : j < used ? "data" : "idle", j < budget ? names[j] : "无此轮预算"));
      move(marker, used ? 25 + (used - 1) * 156 : -140, 109);
      product.set(`sku: ${sku}`, sku === "—" ? "idle" : "data");
      stock.set(`stock: ${count}`, count === "—" ? "idle" : "data");
      result.set(action, used === 3 ? "ok" : budget === 2 ? "warn" : "active");
    };
  },
};
