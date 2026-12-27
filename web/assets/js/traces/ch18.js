window.PYDemo = {
  id: "semaphore-gather", title: "四个查询，两个名额", height: 284,
  first: "async def batch(", last: "return values, peak",
  steps: [
    ["gate = asyncio.Semaphore", "先限制临界区，不限制输入长度", "按输入位置区分四个任务。第 1 个和第 4 个都查商品 3，但不能合并它们的结果。", [0, 0, 0]],
    ["values = await asyncio.gather", "gather 接收四个协程", "下图是一种可行的调度顺序，不是完成顺序的保证。每个任务先申请名额。", [0, 0, 0]],
    [["async with gate", "active +=", "peak = max"], "前两个任务占满名额", "先运行位置 1、2，进入临界区后 active 达到 2。其余任务停在信号量入口。", [2, 0, 2]],
    ["await asyncio.sleep(0)", "挂起不等于交还名额", "两个任务都把执行机会交回事件循环，但尚未退出 async with，后两个任务仍得等。", [2, 0, 2]],
    [["return stocks.get", "active -="], "位置 1 返回 128", "finally 先减计数，离开 async with 时才释放名额。峰值不会回落。", [2, 1, 2]],
    [["return stocks.get", "active -="], "位置 2 查不到商品 999", "字典 get 返回 None。完成的任务仍在结果中占一个位置，不能被过滤掉。", [2, 2, 2]],
    [["async with gate", "active +=", "peak = max"], "剩余两个任务进入", "位置 3 查到的是 0 库存；位置 4 再查商品 3。最多只会同时持有两个名额。", [4, 2, 2]],
    [["return stocks.get", "active -="], "两个任务各自退出", "待处理队列已经清空。所有任务都归还名额，active 回到 0。", [4, 4, 2]],
    ["return values, peak", "按输入位置组装结果", "返回 ([128, None, 0, 128], 2)，不是按完成时间排序。空输入没有任务，峰值为 0。", [4, 4, 2]],
  ],
  draw({ tile, shape, text }) {
    text(12, 18, "等待进入", "note");
    text(12, 109, "持有名额", "note");
    text(12, 202, "返回值（按输入顺序）", "note");
    shape("path", { d: "M10 84H470M10 177H470", class: "guide" });
    const slots = [0, 1].map(i => tile(121 + i * 122, 131, 116, "空位", "", "idle"));
    const metrics = text(329, 109, "", "key");
    const ids = [3, 999, 2, 3], values = ["128", "None", "0", "128"];
    const tasks = ids.map((pid, i) => tile(11 + 116 * i, 37, 110, `#${i + 1}  id=${pid}`));
    return (step, [entered, done, peak]) => {
      metrics.textContent = `active = ${entered - done}    peak = ${peak}`;
      slots.forEach((slot, i) => slot.set(i === 0 ? "空位 1" : "空位 2", "idle"));
      tasks.forEach((task, i) => {
        const working = i < entered && i >= done;
        const home = 11 + i * 116;
        task.move(working ? 124 + (i % 2) * 122 : home, i < done ? 227 : working ? 131 : 37);
        task.set(i < done ? values[i] : `#${i + 1}  id=${ids[i]}`, i < done ? "data" : working ? "active" : "");
      });
    };
  },
};
