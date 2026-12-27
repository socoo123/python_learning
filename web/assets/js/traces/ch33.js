window.PYDemo = {
  id: "quota-cache", title: "请求数与模型调用数", height: 252,
  first: "def chat(body:", last: "return {**cache[key]",
  steps: [
    ["def chat(body:", "空对象：422，没进路由", "缺少 query，在函数执行前就被拒绝。账本、缓存和模型计数都没有变化。", [0, 0, 0, 0, "422 · 未进入 chat"]],
    [["used =", "ledger[", "key ="], "A 第一次提问，先扣请求配额", "A 已用 1 次。缓存键包含用户和问题，不是只有问题。", [1, 1, 0, 0, "检查 A 的缓存"]],
    [["if not hit", "cache[key] ="], "A 未命中，调用模型一次", "回声对象生成答复，结果存到 A 的键下。B 仍没有自己的缓存。", [1, 1, 0, 1, "200 · 新生成"]],
    [["ledger[", "hit =", "return {**cache"], "A 第二次提问，命中缓存", "先扣配额，再复用结果。A 的两次请求只触发一次模型调用。", [2, 2, 0, 1, "200 · 使用缓存"]],
    [["if used >=", "raise HTTPException(429"], "A 的第三次请求被拦截", "条件成立，直接返回 429。即使用同一句话提问，也没有机会查缓存。", [3, 2, 0, 1, "429 · 配额已用完"]],
    [["key =", "cache[key] =", "return {**cache"], "B 第一次问同一个问题", "B 不能复用 A 的缓存，发生第二次模型调用。三次成功响应中只有两次生成，新增输出估算共 6 个 token。", [4, 2, 1, 2, "200 · B 单独生成"]],
  ],
  draw({ shape, move, tile, text }) {
    const labels = ["{}", "A ①", "A ②", "A ③", "B ①"];
    const requests = labels.map((s, i) => tile(9 + i * 93, 10, 87, s));
    const marker = shape("path", { d: "M0 0H76", class: "pointer moving" });
    const a = tile(10, 77, 220, "用户 A", "无缓存");
    const b = tile(250, 77, 220, "用户 B", "无缓存");
    const model = text(240, 163, "", "key");
    const response = tile(10, 193, 460, "");
    return (_, [offset, usedA, usedB, calls, result]) => {
      requests.forEach((el, i) => el.set(labels[i], offset === i ? "active" : ""));
      move(marker, 14 + 93 * offset, 53);
      a.set(`A 已用 ${usedA} / 2`, offset === 3 ? "warn" : "data", calls ? "已缓存：你好" : "无缓存");
      b.set(`B 已用 ${usedB} / 2`, usedB ? "data" : "idle", usedB ? "已缓存：你好" : "无缓存");
      model.textContent = `放行 ${usedA + usedB} 次　·　模型调用 ${calls} 次`;
      response.set(result, offset === 0 || offset === 3 ? "fail" : "active");
    };
  },
};
