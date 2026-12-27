window.PYDemo = {
  id: "evidence-threshold", title: "第一名也可能不及格", height: 248,
  first: "def quote(q, docs", last: "return f\"{text}[资料1]",
  steps: [
    ["rows =", "两个互相垂直的资料向量", "售后资料方向是 (1, 0)，电池手册是 (0, 1)。下方虚线是允许作答的最低分。", ["几天能退？", null, null, "等待比较"]],
    ["best = max", "问题一：(4, 3) 的长度是 5", "两个余弦分数分别是 4/5 和 3/5。售后资料排在前面。", ["几天能退？", .8, .6, "最高 0.8"]],
    [["ref, text, _", "return f\"{text}"], "0.8 达到门槛，引用售后条款", "回答引用原文，资料 1 指向售后 v3 的第 2 片。分数不是正确率。", ["几天能退？", .8, .6, "引用：售后v3#2"]],
    [["best = max", "return f\"{text}"], "问题二：(0, 1) 与手册方向一致", "电池手册得 1，售后资料得 0。同样的资料编号在这次回答中指向不同来源。", ["电池多大？", 0, 1, "引用：手册v1#4"]],
    ["best = max", "问题三：(1, 1) 与两者等距", "两项都是 1/√2，约 0.707。max 会取先出现的一项，但第一名还要再过门槛。", ["能分期吗？", Math.SQRT1_2, Math.SQRT1_2, "并列 · 均低于门槛"]],
    [["if best is None", "return \"不知道\""], "有候选，但不够强", "最高分小于 0.75，直接返回“不知道”和空来源，不拿最接近的条款凑答案。", ["能分期吗？", Math.SQRT1_2, Math.SQRT1_2, "拒答 · 来源为空"]],
    [["best = max", "if best is None", "return \"不知道\""], "空库也要能拒答", "max 的 default 是 None。or 左边已为真，不会访问 best[2]。", ["空库", null, null, "拒答 · 无候选"]],
  ],
  draw({ text, shape, tile }) {
    const question = text(240, 20, "", "strong");
    const plots = ["售后v3#2", "手册v1#4"].map((name, i) => {
      const y = 70 + 60 * i;
      text(10, y + 12, name, "note");
      shape("rect", { x: 116, y, width: 282, height: 24, fill: "#e5ebe8", rx: 3 });
      const bar = shape("rect", { x: 116, y, height: 24, rx: 3, class: "meter" });
      const score = text(437, y + 12, "—", "strong");
      return { bar, score };
    });
    const cutoff = 116 + 282 * .75;
    shape("path", { d: `M${cutoff} 58v109`, stroke: "#753f13", "stroke-width": 2, "stroke-dasharray": "5 3" });
    text(cutoff, 46, "门槛 0.75", "minor");
    text(116, 174, "0", "minor");
    text(398, 174, "1", "minor");
    const decision = tile(15, 198, 450, "等待比较");
    return (i, [q, a, b, label]) => {
      question.textContent = q;
      plots.forEach(({ bar, score }, j) => {
        const n = j ? b : a;
        bar.style.width = `${282 * (n ?? 0)}px`;
        bar.setAttribute("fill", n >= .75 ? "#285e9f" : "#859691");
        score.textContent = n === null ? "—" : String(+n.toFixed(3));
      });
      decision.set(label, i >= 4 ? "warn" : i >= 2 ? "ok" : "active");
    };
  },
};
