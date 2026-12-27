window.PYDemo = {
  id: "lru-order", title: "谁被 LRU 淘汰", height: 260,
  first: "@lru_cache(maxsize=2)", last: "print(price.cache_info()",
  steps: [
    ["@lru_cache", "容量是 2，开始时没有缓存", "按 ABACB 的顺序查价。左槽放较久未用的键，右端是刚使用的键。", ["", 0, "等待查询"]],
    ["return amount", "A 未命中，读出 80", "缓存写入 A。此时只有一项，它既是最早也是最近使用的。", ["A", 0, "返回 80"]],
    ["return amount", "B 未命中，读出 15", "两格用满。若下一次查询的是新键，应当淘汰 A。", ["AB", 0, "返回 15"]],
    ["print([price", "再查 A，只调整顺序", "命中时不进入 price 函数体。A 变成最近使用的键，B 变成下一次淘汰的候选。", ["BA", 1, "命中 · 返回 80"]],
    ["return amount", "C 到来，B 被挤出", "在容量上限插入 C。刚刚命中过 A，所以淘汰的是 B，不是最先插入的 A。", ["AC", 1, "淘汰 B · 返回 60"]],
    ["return amount", "最后的 B 要重新计算", "B 已经不在缓存，重算 15，再淘汰当前最久未用的 A。", ["CB", 1, "淘汰 A · 返回 15"]],
    ["print(price.cache_info()", "核对 cache_info", "5 次调用只有第 3 次命中。缓存仍有两条，顺序是 C、B。", ["CB", 1, "currsize = 2"]],
  ],
  draw({ tile, text, shape, move }) {
    const stream = Array.from("ABACB");
    const calls = stream.map((name, i) => tile(15 + i * 92, 10, 82, name));
    const pointer = shape("path", { d: "M-6 6L0 0L6 6", class: "pointer" });
    const slots = [18, 251].map((x, i) => {
      text(x + 105, 79, i ? "右端 · 最近使用" : "左端 · 最久未用", "minor");
      return tile(x, 128, 210, "空", "", "idle").el;
    });
    const cards = Object.entries({ A: 80, B: 15, C: 60 }).map(([key, price]) => {
      const { el } = tile(0, 128, 210, `${key}  ·  ${price}`, "", "data");
      el.style.transition = "none";
      return [key, el];
    });
    const metrics = text(240, 210, "", "strong");
    const result = text(240, 241, "", "key");
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const at = (slot, dy = 0) => `translate(${18 + slot * 233}px, ${128 + dy}px)`;
    let previous = "";
    return (step, [order, hits, note], adjacent) => {
      calls.forEach((cell, j) => cell.set(stream[j], j + 1 === step ? "active" : ""));
      move(pointer, step >= 1 && step <= 5 ? 56 + 92 * (step - 1) : -60, 51);
      slots.forEach((slot, i) => { slot.style.visibility = order[i] ? "hidden" : "visible"; });
      const swap = order.length === 2 && previous === order[1] + order[0];
      for (const [key, el] of cards) {
        const from = previous.indexOf(key), to = order.indexOf(key);
        for (const animation of el.getAnimations()) animation.cancel();
        el.style.opacity = to < 0 ? 0 : 1;
        if (to >= 0) el.style.transform = at(to);
        if (!adjacent || reduced.matches || from === to) continue;
        if (swap) {
          // 命中项走上方，另一项走下方，倒放也沿原路返回。
          const dy = key === "A" ? -24 : 24;
          el.animate({ transform: [at(from), at(from, dy), at(to, dy), at(to)], offset: [0, .22, .78, 1] },
            { duration: 480, easing: "ease-in-out" });
        } else if (from >= 0 && to >= 0) {
          el.animate({ transform: [at(from), at(to)] }, { delay: 100, duration: 280, fill: "backwards", easing: "ease-in-out" });
        } else {
          // 满载时先移除旧键、再平移保留项，最后才写入新键。
          const full = previous.length === 2 && order.length === 2;
          el.animate({ opacity: to < 0 ? [1, 0] : [0, 1] },
            { delay: full && to >= 0 ? 380 : 0, duration: full ? 100 : 180, fill: "backwards" });
        }
      }
      previous = order;
      metrics.textContent = `命中 ${hits} 次　未命中 ${Math.min(5, step) - hits} 次`;
      const query = stream[step - 1];
      result.textContent = query ? `${query} · ${note}` : note;
    };
  },
};
