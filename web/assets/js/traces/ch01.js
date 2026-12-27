window.PYDemo = {
  id: "stock-split", title: "库存分流", height: 238,
  first: "def split_stock(", last: "return empty, unknown",
  steps: [
    ["empty, unknown =", "先建两张空清单", "上排是原始 JSON。每次只读一条记录，两个列表分别保存缺货和未上报的 SKU。", [-1, 0, "等待第一条记录"]],
    ["stock = row.get", "a 的库存是整数 0", "0 和 None 都是假值，但 0 是仓库确实上报的数字。", [0, 0, "stock = 0"]],
    [["elif stock == 0", "empty.append"], "把 a 放进 empty", "先排除了 None，接下来相等比较成立。只改变缺货清单。", [0, 1, "0 == 0  成立"]],
    ["stock = row.get", "b 上报了 null", "键存在。json.loads 已把 null 转换成 Python 的 None。", [1, 1, "stock = None"]],
    [["if stock is None", "unknown.append"], "把 b 放进 unknown", "这一条命中第一个分支，后面的 elif 不再执行。", [1, 2, "stock is None  成立"]],
    [["if stock is None", "elif stock == 0"], "c 有 5 件，两个列表都不变", "5 既不是 None 也不等于 0。循环继续，不需要专门写一个 else。", [2, 2, "stock = 5  ·  跳过"]],
    ["stock = row.get", "d 这条记录没有 stock 键", "get 在缺键时默认返回 None。若换成 row[\"stock\"]，这里会抛出 KeyError。", [3, 2, "缺键  ·  get 返回 None"]],
    [["if stock is None", "unknown.append"], "把 d 接在 b 后面", "这里允许把“上报了 null”和“未传字段”合并。若业务要区分，先用 in 查键。", [3, 3, "stock is None  成立"]],
    ["return empty, unknown", "返回一个元组", "四条记录只读一遍。返回值是 (['a'], ['b', 'd'])，每张清单都保留上报顺序。", [-1, 3, "读完 4 条  ·  返回两张清单"]],
    [["for row in rows", "return empty, unknown"], "第二次调用：空输入", "新的一次函数调用重新创建两个列表，循环体执行零次，返回 ([], [])。", [-1, 0, "rows = []"]],
  ],
  draw({ tile, text, move, shape }) {
    const inputs = ["0", "null", "5", "缺键"];
    const names = ["a", "b", "c", "d"];
    const cells = names.map((name, i) => tile(10 + i * 118, 10, 106, name, inputs[i]));
    const pointer = shape("path", { d: "M-6 7 L0 1 L6 7", class: "pointer moving" });
    const current = text(240, 99, "", "key");
    shape("path", { d: "M10 122H470 M240 133V226", class: "guide" });
    text(119, 146, "empty · 已缺货", "strong");
    text(360, 146, "unknown · 未上报", "strong");
    const empty = text(119, 192, "[]", "minor");
    const unknown = text(360, 192, "[]", "minor");
    const tokens = [[87, "a"], [289, "b"], [369, "d"]].map(([x, name]) => {
      const token = tile(x, 166, 64, name, "", "data");
      token.el.classList.add("arrival");
      return { x, token };
    });
    return (step, [reading, placed, message]) => {
      current.textContent = message;
      cells.forEach((el, i) => el.set(step === 9 ? "—" : names[i], reading === i ? "active" : "", step === 9 ? "空" : inputs[i]));
      move(pointer, reading < 0 ? -20 : reading * 118 + 63, 71);
      empty.textContent = placed ? "" : "[]";
      unknown.textContent = placed >= 2 ? "" : "[]";
      tokens.forEach(({ x, token }, i) => {
        token.el.style.opacity = i < placed ? 1 : 0;
        token.move(x, i < placed ? 174 : 166);
      });
    };
  },
};
