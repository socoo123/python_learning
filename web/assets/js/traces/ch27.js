window.PYDemo = {
  id: "alert-replay", title: "告警为什么又发了一次", height: 249,
  first: "def replay(", last: "yield sent",
  steps: [
    ["streak, muted =", "先分开两个目标的状态", "上排 D 代表磁盘，B 代表数据库。每个目标各自累计，只有决定发通知时才消费 HTTP 回执。", [0, 0, false, false, 0, "—"]],
    ["streak[key] =", "磁盘首次失败", "还没达到连续两次的门槛。没有尝试发送，所以输出 None。", [1, 0, false, false, 0, "None"]],
    ["streak[key] =", "数据库也首次失败", "这不是磁盘的第二次失败。两个目标都只有一次，不发通知。", [1, 1, false, false, 0, "None"]],
    [["sent = 200", "if sent"], "磁盘失败两次，通知返回 503", "尝试发送但没有送达，返回 False。不能把磁盘加入静默集合。", [2, 1, false, false, 1, "False"]],
    [["sent = 200", "muted.add"], "数据库通知成功", "第二个回执 204 也是成功。只静默数据库，磁盘仍可重试。", [2, 2, false, true, 2, "True"]],
    [["if streak[key]", "muted.add"], "磁盘第三次失败，重试送达", "条件是大于等于 2。上次 503 未静默，这次拿到 200，才把磁盘加入集合。", [3, 2, true, true, 3, "True"]],
    [["if streak[key]", "yield sent"], "仍在故障中，不再重复推送", "连败次数增加，但磁盘已经静默。最后一个 HTTP 回执还没有被消费。", [4, 2, true, true, 3, "None"]],
    [["streak.pop", "muted.discard"], "磁盘恢复", "清掉磁盘的连败和静默标志，不影响数据库。", [0, 2, false, true, 3, "None"]],
    ["streak[key] =", "磁盘再次故障", "这是恢复后的第一次失败，从 1 重新计数。", [1, 2, false, true, 3, "None"]],
    [["sent = 200", "muted.add"], "新故障第二次失败", "取到最后一个 200，重新静默磁盘。九次检测只尝试了四次通知。", [2, 2, true, true, 4, "True"]],
  ],
  draw({ tile, shape, text, move }) {
    const stream = Array.from("DBDBDDDDD");
    const rows = stream.map((s, i) => tile(10 + i * 52, 11, 44, i === 6 ? "D 好" : s));
    const cursor = shape("path", { d: "M0 0H42", class: "pointer moving" });
    const disk = tile(10, 75, 223, "磁盘 D", "监听");
    const db = tile(247, 75, 223, "数据库 B", "监听");
    const replies = [503, 204, 200, 200];
    text(15, 173, "回执", "note");
    const status = replies.map((n, i) => tile(72 + i * 102, 155, 92, n));
    const sent = text(240, 221, "", "key");
    return (step, [a, b, aMuted, bMuted, count, output]) => {
      move(cursor, step ? 11 + 52 * (step - 1) : -50, 55);
      rows.forEach((row, i) => row.set(i === 6 ? "D 好" : stream[i], step === i + 1 ? "active" : ""));
      disk.set(`磁盘 · 连败 ${a}`, aMuted ? "warn" : "data", aMuted ? "静默" : "未静默");
      db.set(`数据库 · 连败 ${b}`, bMuted ? "warn" : "data", bMuted ? "静默" : "未静默");
      status.forEach((el, j) => el.set(replies[j], j >= count ? "idle" : replies[j] === 503 ? "fail" : "ok"));
      sent.textContent = `消耗 ${count} / 4 个回执　·　sent = ${output}`;
    };
  },
};
