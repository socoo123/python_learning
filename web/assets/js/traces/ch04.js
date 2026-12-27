window.PYDemo = {
  id: "closure-cache", title: "闭包保留了什么", height: 223,
  first: "def remember(", last: "return wrapper",
  steps: [
    [["def remember(", "cache = {}"], "定义阶段，只建一次字典", "@remember 把原始 shipping 函数交给 remember。此时尚未计算运费。", [0, 0, "空字典", "还没有调用"]],
    [["wrapper.miss_count =", "return wrapper"], "名字改指向 wrapper", "装饰器返回包装函数。虽然 remember 已返回，原函数和字典仍然被闭包引用。", [1, 0, "空字典", "包装完成"]],
    ["if args not in cache", "第一次查询：键不存在", "传入一个位置参数，args 是单元素元组 ('本地',)。第一次才会执行原函数。", [2, 0, "空字典", "查找 ('本地',)"]],
    [["wrapper.miss_count +=", "cache[args] ="], "缓存值为 0 的结果", "先计一次未命中，再调用原函数，计算出本地运费 0。赋值成功后，字典已有这个键。", [3, 1, "('本地',) : 0", "写入缓存"]],
    ["return cache[args]", "第一次返回 0", "离开 wrapper 不会清空字典。下一次调用仍会看到同一份缓存。", [1, 1, "('本地',) : 0", "返回 0"]],
    [["if args not in cache", "return cache[args]"], "第二次直接命中", "键存在，跳过计次和计算。若用 if not cache.get(args)，这里会把 0 误判为未命中。", [2, 1, "('本地',) : 0", "命中 · 返回 0"]],
  ],
  draw({ tile, shape, text, move }) {
    const sites = ["定义时", "wrapper", "查键", "调用 fn"];
    const track = sites.map((s, i) => tile(10 + i * 117, 12, 109, s));
    const marker = shape("path", { d: "M0 0h84", class: "pointer moving" });
    text(244, 84, "wrapper 闭包持有的对象", "strong");
    const cache = tile(10, 104, 228, "cache", "空字典", "data");
    const original = tile(248, 104, 220, "fn", "原始 shipping");
    const count = text(121, 195, "", "strong");
    const action = text(358, 195, "", "key");
    return (_, [at, misses, value, result]) => {
      move(marker, at * 117 + 22, 55);
      track.forEach((t, i) => t.set(sites[i], i === at ? "active" : ""));
      cache.set("cache", at === 3 ? "active" : "data", value);
      original.set("fn", at === 3 ? "active" : "");
      count.textContent = `miss_count = ${misses}`;
      action.textContent = result;
    };
  },
};
