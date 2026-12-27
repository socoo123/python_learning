window.PYDemo = {
  id: "generator-resume", title: "生成器从哪继续", height: 244,
  first: "def errors(", last: "return first, 1 + sum",
  steps: [
    ["hits =", "创建流水线，还没读日志", "errors 和生成表达式都是惰性的。直到消费者要值，迭代器才向前移动。", [0, "未启动", "—", "—"]],
    [["first = next", "if 'ERROR'"], "next 拉取第一个结果", "第 1 行只是 INFO，不执行 yield。为了满足同一次 next 请求，继续读下一行。", [1, "INFO 被跳过", "—", "—"]],
    ["yield number", "第 2 行交给下游", "errors 产出 (2, 'ERROR redis timeout')，停在 yield。下游看到 redis，留下行号 2。", [2, "yield 第 2 行", "—", "—"]],
    ["first = next", "首个命中已经被取走", "first 保存整数 2。把第一个结果计入总数需要显式加 1。", [2, "暂停在第 2 行", 2, 0]],
    [["return first, 1 + sum", "hits ="], "sum 续读第 3 行", "errors 的筛选通过，但 ERROR db 不含 redis。下游丢弃它，first 不变。", [3, "db 被下游过滤", 2, 0]],
    [["yield number", "return first, 1 + sum"], "第 4 行贡献一个命中", "redis down 通过两层过滤。sum 只数到这个剩余的结果。", [4, "yield 第 4 行", 2, 1]],
    ["return first, 1 + sum", "返回 (2, 2)", "一个 2 是首次命中的行号，另一个是 1 加剩余命中数。日志不会从头再读一次。", [5, "迭代器耗尽", 2, 1]],
    [["if first is None", "return None, 0"], "没有匹配行时提前返回", "只有 WARN redis 或完全没日志时，next 的默认值是 None，结果都是 (None, 0)。", [0, "另一输入：无命中", "None", "—"]],
  ],
  draw({ shape, tile, text, move }) {
    const rows = ["INFO ok", "ERROR redis timeout", "ERROR db", "ERROR redis down"];
    const frame = shape("rect", { x: 8, y: 0, width: 276, height: 34, rx: 5, fill: "#e3efff", stroke: "#295da0", class: "moving" });
    const logs = rows.map((s, i) => text(20, 25 + 39 * i, `${i + 1}   ${s}`, "note"));
    const first = tile(304, 9, 162, "first", "—");
    const rest = tile(304, 87, 162, "剩余命中", "—");
    shape("path", { d: "M10 165H470", class: "guide" });
    const stage = tile(10, 181, 276, "");
    const count = text(383, 199, "", "key");
    return (i, [row, action, head, more]) => {
      move(frame, 0, row > 0 && row < 5 ? 8 + 39 * (row - 1) : -50);
      logs.forEach((line, n) => { line.style.opacity = i === 7 || n + 1 < row ? .58 : 1; });
      first.set("first", head === "—" ? "idle" : "data", head);
      rest.set("剩余命中", more === "—" ? "idle" : "data", more);
      stage.set(action, row === 5 ? "ok" : "active");
      count.textContent = i === 7 ? "返回 (None, 0)" : i === 6 ? "1 + 1 = 2" : `已读 ${Math.min(4, row)} / 4`;
    };
  },
};
