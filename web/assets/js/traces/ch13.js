window.PYDemo = {
  id: "http-retries", title: "哪次请求该停止", height: 236,
  first: "def lookup(client", last: "return r.json()",
  steps: [
    ["for attempt in", "最多三次，首次也算", "每次 replay 都是一条独立请求链。下排数字是已发出的请求数，不是重试次数。", [[], "准备发送 GET"]],
    [["except (httpx.ConnectTimeout", "continue"], "第 1 次：读超时", "还没拿到 HTTP 响应，只能在异常分支决定是否继续。还可以再发两次。", [["超时"], "没有 Response"]],
    ["if r.status_code in", "第 2 次：收到 503", "这一次有响应对象。命中可重试状态码，且 attempt < 3，因此继续。", [["超时", 503], "剩余一次"]],
    ["return r.json()", "第 3 次：收到 200", "raise_for_status 没有抛错，取出库存 8。总共发了三次请求。", [["超时", 503, 200], "库存 8 · 返回"]],
    [["if r.status_code == 404", "return None"], "换一条请求：404", "实例约定商品不存在就返回 None。不存在不是临时故障。", [[404], "结果为 None"]],
    ["r.raise_for_status()", "401 后面即使排着 200 也不读", "401 不在允许重试的集合里，立即抛出 HTTPStatusError。replay 只记录到一次调用。", [[401], "401 · 终止"]],
    [["if r.status_code in", "r.raise_for_status()"], "第三次依然是 504", "两次 503 已经用掉两次机会。最后一次即便是临时故障，也不能发第 4 个请求。", [[503, 503, 504], "504 · 预算耗尽"]],
  ],
  draw({ tile, shape, text, move }) {
    text(240, 21, "GET  /products/7", "strong");
    const attempts = [1, 2, 3].map(n => tile(10 + 157 * (n - 1), 48, 145, `第 ${n} 次`, "未发送"));
    const marker = shape("path", { d: "M0 0H120", class: "pointer moving" });
    const sent = tile(10, 145, 145, "已发送", "0 次");
    const result = tile(167, 145, 302, "处理结果", "等待");
    return (step, [values, action]) => {
      attempts.forEach((el, i) => {
        const v = values[i];
        el.set(`第 ${i + 1} 次`, !v ? "idle" : v === 200 ? "ok" : v === 401 || v === 504 ? "fail" : "warn", v || "未发送");
      });
      move(marker, values.length ? 23 + (values.length - 1) * 157 : -140, 116);
      sent.set("已发送", "data", `${values.length} 次`);
      result.set("处理结果", step > 4 ? "fail" : "active", action);
    };
  },
};
