window.PYDemo = {
  id: "deque-windows", title: "两个方向的滑动窗口", height: 244,
  first: "paths, errors = deque", last: "errors.appendleft",
  steps: [
    ["paths, errors =", "每个窗口只能容纳两项", "路径从右放入；只有错误码才从左放入。这里的序号指日志顺序，不是状态码。"],
    [["paths.append", "errors.appendleft"], "第 1 条：/pay 返回 500", "先把路径放在队尾。500 是错误，再把状态码放在错误队首。"],
    [["paths.append", "errors.appendleft"], "第 2 条：/pay 返回 404", "两个队列都满了。最新路径在右边，最新错误却在左边。"],
    [["paths.append", "errors.appendleft"], "第 3 条：/pay 返回 503", "右边追加路径，最左的第 1 条路径被挤掉。左边放入 503，最右的 500 被挤掉。"],
    [["paths.append", "if log.status"], "第 4 条：/cart 返回 200", "路径换成最后两条；200 不进入错误窗口，最近两次错误仍是 503 和 404。"],
  ],
  draw({ tile, text, shape }) {
    const paths = ["/pay", "/pay", "/pay", "/cart"];
    const codes = [500, 404, 503];
    text(240, 22, "paths.append  ·  从右端加入", "key");
    text(240, 143, "errors.appendleft  ·  从左端加入", "key");
    for (const x of [60, 246]) {
      tile(x, 45, 174, "空", "", "idle");
      tile(x, 167, 174, "空", "", "idle");
    }
    shape("path", { d: "M467 63H432m9 -8l-9 8 9 8M12 185H48m-9 -8l9 8-9 8", class: "pointer" });
    const records = paths.map((p, i) => tile(490, 45, 174, `#${i + 1}   ${p}`, "", "data"));
    const errors = codes.map(n => tile(-190, 167, 174, n, "", "warn"));
    const pathState = text(240, 104, "", "minor");
    const errorState = text(240, 226, "", "minor");
    return step => {
      records.forEach((item, i) => {
        const slot = i - Math.max(step - 2, 0);
        item.move(i >= step ? 490 : slot < 0 ? -190 : 60 + 186 * slot, 45);
      });
      const count = Math.min(3, step);
      errors.forEach((item, i) => {
        const slot = count - 1 - i;
        item.move(slot < 0 ? -190 : slot > 1 ? 490 : 60 + 186 * slot, 167);
      });
      pathState.textContent = step > 2 ? `左端移出 #${step - 2} 的路径` : `路径 ${step} / 2`;
      errorState.textContent = ["错误 0 / 2", "错误 1 / 2", "错误 2 / 2", "右端移出 500", "200 不入队，窗口不变"][step];
    };
  },
};
