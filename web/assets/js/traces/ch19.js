window.PYDemo = {
  id: "stock-transaction", title: "回滚把库存还给谁", height: 243,
  first: "def buy(code", last: "return \"成功\"",
  steps: [
    ["with SessionLocal.begin()", "第一笔：A 买 2 件", "初始有 3 件键盘，尚无订单。右边是已提交记录，左边是本次事务中的值。", [3, 3, "无订单", "开始事务", "A × 2"]],
    [[".where(Product.id", ".values(stock=", "if db.execute"], "UPDATE 命中一行", "库存足够，事务内暂时剩 1 件。订单尚未提交，持久结果仍是 3 件。", [1, 3, "无订单", "暂扣 2 件", "A × 2"]],
    [["db.add(Order", "return \"成功\""], "A 首次写入，提交成功", "退出 begin 作用域，写单和扣库存一起提交。库存 1，订单 A 的数量为 2。", [1, 1, "A × 2", "提交", "A × 2"]],
    [[".values(stock=", "if db.execute"], "第二笔：同一单号 A 又买 1 件", "库存条件依然满足。此刻事务内是 0，不能据此断言最后一件已卖出。", [0, 1, "A × 2", "暂扣 1 件", "A × 1"]],
    ["db.add(Order", "追加订单，准备刷新", "add 先把订单交给会话。离开事务块时 flush 发出 INSERT，重复主键 A 触发 IntegrityError。", [0, 1, "A × 2", "单号冲突", "A × 1"]],
    ["with SessionLocal.begin()", "回滚，刚才的扣减也撤销", "异常退出事务。调用方捕获异常，打印“写单失败”。已提交订单始终只有第一笔 A。", [1, 1, "A × 2", "回滚至 1 件", "A × 1"]],
    [["if db.execute", "return \"库存不足\""], "第三笔：B 想买 2 件", "只有 1 件，条件更新命中 0 行，直接拒单。库存仍为 1，订单表里只有 A。", [1, 1, "A × 2", "库存不足", "B × 2"]],
  ],
  draw({ tile, text, shape }) {
    const request = tile(10, 10, 142, "A × 2");
    const result = tile(174, 10, 296, "");
    text(120, 80, "本次事务看到的库存", "strong");
    text(359, 80, "已提交的库存", "strong");
    shape("path", { d: "M240 65V230", class: "guide" });
    const bars = [19, 258].map(x => {
      shape("rect", { x, y: 106, width: 201, height: 22, rx: 4, fill: "#e5e9e4" });
      const fill = shape("rect", { x, y: 106, height: 22, rx: 4, fill: x === 19 ? "#356db1" : "#247366", class: "meter" });
      for (let i = 1; i <= 2; i++) shape("path", { d: `M${x + 67 * i} 106v22`, stroke: "#fffdf7", "stroke-width": 3 });
      return [fill, text(x + 100, 154, "", "strong")];
    });
    const saved = tile(20, 187, 440, "", "", "data");
    return (i, [pending, actual, order, action, input]) => {
      request.set(input);
      result.set(action, [4, 6].includes(i) ? "fail" : i === 2 ? "ok" : "active");
      bars.forEach(([rect, count], j) => {
        const value = j ? actual : pending;
        rect.style.width = `${67 * value}px`;
        count.textContent = `${value} 件`;
      });
      saved.set(`订单表：${order}`, "data");
    };
  },
};
