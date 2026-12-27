/** 一段例题只有一份源代码。按语句定位，保留原始缩进、高亮和输入输出。 */
(function (root) {
  "use strict";
  const { h } = root.PYDom;
  const ns = "http://www.w3.org/2000/svg";

  function drawing(height) {
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", `0 0 480 ${height}`);
    svg.setAttribute("aria-hidden", "true");
    function shape(name, attrs, parent = svg) {
      const el = document.createElementNS(ns, name);
      for (const [k, value] of Object.entries(attrs)) el.setAttribute(k, value);
      parent.append(el);
      return el;
    }
    function text(x, y, value, cls = "", parent) {
      const el = shape("text", { x, y, class: cls }, parent);
      el.textContent = value;
      return el;
    }
    function move(node, x, y) { node.style.transform = `translate(${x}px, ${y}px)`; }
    function tile(x, y, width, title, detail = "", tone = "") {
      const el = shape("g", { class: "tile" });
      const tall = Boolean(detail);
      shape("rect", { width, height: tall ? 58 : 36, rx: 7 }, el);
      const name = text(width / 2, tall ? 19 : 18, title, "strong", el);
      const sub = tall && text(width / 2, 41, detail, "minor", el);
      move(el, x, y);
      el.dataset.tone = tone;
      return {
        el,
        move: (x, y) => move(el, x, y),
        set(value, tone = "", note) {
          name.textContent = value;
          el.dataset.tone = tone;
          if (sub && note !== undefined) sub.textContent = note;
        },
      };
    }
    return { svg, shape, text, tile, move };
  }

  // highlight.js 的字符串和注释可能跨行。按文本节点拆分，不从 HTML 字符串中间切标签。
  function numberLines(code) {
    const lines = [];
    function newLine() {
      const line = h("span", { class: "trace-line", "data-line": lines.length + 1 });
      lines.push(line);
      return line;
    }
    let line = newLine();
    const tokens = document.createTreeWalker(code, NodeFilter.SHOW_TEXT);
    for (let node = tokens.nextNode(); node; node = tokens.nextNode()) {
      const parts = node.data.split("\n");
      for (const [i, part] of parts.entries()) {
        if (i) line = newLine();
        if (!part) continue;
        const cls = node.parentElement === code ? "" : node.parentElement.className;
        line.append(cls ? h("span", { class: cls, text: part }) : part);
      }
    }
    if (code.textContent.endsWith("\n")) lines.pop();
    return lines;
  }

  function mount(panel, pre, toolbar, source) {
    const demo = root.PYDemo;
    if (!source.includes(demo.first)) return;
    const code = pre.querySelector("code");
    const lines = numberLines(code);
    const find = (part, start = 0) => lines.findIndex((line, i) => i >= start && line.textContent.trimStart().startsWith(part));
    const start = find(demo.first), end = find(demo.last, start);
    const highlights = demo.steps.map(([parts]) => [parts].flat().map(part => find(part, start)));
    if (start < 0 || end < start || highlights.flat().some(i => i < start || i > end)) {
      console.error(`演示 ${demo.id} 的代码已变化，请更新语句定位。`);
      return;
    }
    const graph = drawing(demo.height);
    const paint = demo.draw(graph);
    const title = h("strong", { text: demo.title, id: `${demo.id}-name` });
    const count = h("span", { class: "trace-count" });
    const caption = h("strong");
    const detail = h("p");
    const last = demo.steps.length - 1;
    const seek = h("input", { type: "range", min: 0, max: last, value: 0, "aria-label": "定位演示步骤" });
    const btn = (type, text, onclick) => h("button", { type: "button", class: `trace-${type}`, text, onclick });
    const previous = btn("previous", "上一步", () => go(index - 1));
    const play = btn("play", "播放", toggle);
    const next = btn("next", "下一步", () => go(index + 1));
    const reset = btn("reset", "重置", () => go(0));
    const speed = btn("speed", "1×", () => {
      pace = pace === 1 ? 1.5 : pace === 1.5 ? 2 : 1;
      speed.textContent = `${pace}×`;
      if (timer) schedule();
    });
    speed.title = "切换播放速度";
    const figure = h("figure", { class: "trace", id: demo.id, "data-trace-title": demo.title,
      tabindex: "0", "aria-labelledby": title.id,
      "aria-keyshortcuts": "ArrowLeft ArrowRight Space Home End" }, [
      h("figcaption", {}, [title, count]), graph.svg, seek,
      h("div", { class: "trace-controls" }, [previous, play, next, reset, speed]),
      h("div", { class: "trace-note", "aria-live": "polite", "aria-atomic": "true" }, [caption, detail]),
    ]);
    const layout = h("div", { class: "trace-layout" });
    pre.before(layout);
    layout.append(figure, pre);
    code.replaceChildren();
    for (const [kind, a, b] of [["before", 0, start], ["focus", start, end + 1], ["after", end + 1, lines.length]]) {
      if (a === b) continue;
      const part = h("span", { class: `trace-part trace-${kind}` });
      for (let i = a; i < b; i++) part.append(lines[i], "\n");
      code.append(part);
    }
    const viewButton = btn("view", "只看代码", () => {
      stop();
      const plain = layout.classList.toggle("plain");
      viewButton.textContent = plain ? "显示图解" : "只看代码";
      viewButton.setAttribute("aria-expanded", String(!plain));
    });
    viewButton.setAttribute("aria-expanded", "true");
    toolbar.append(viewButton);

    let index = 0, timer = 0, pace = 1;
    function stop() {
      clearTimeout(timer);
      timer = 0;
      play.textContent = index === last ? "重播" : "播放";
      figure.dataset.playing = "false";
    }
    function show(i) {
      const adjacent = Math.abs(index - i) === 1;
      figure.classList.toggle("trace-jump", !adjacent);
      for (const n of highlights[index]) lines[n].classList.remove("active");
      index = i;
      const [, name, explanation, state] = demo.steps[i];
      for (const n of highlights[i]) lines[n].classList.add("active");
      paint(i, state, adjacent);
      caption.textContent = name;
      detail.textContent = explanation;
      count.textContent = `${i + 1} / ${last + 1}`;
      seek.value = i;
      seek.setAttribute("aria-valuetext", `第 ${i + 1} 步：${name}`);
      figure.dataset.step = i + 1;
      previous.disabled = reset.disabled = i === 0;
      next.disabled = i === last;
      if (i === last) stop();
    }
    function go(i) {
      stop();
      show(Math.max(0, Math.min(last, i)));
      play.textContent = index === last ? "重播" : "播放";
    }
    function schedule() {
      clearTimeout(timer);
      timer = setTimeout(() => {
        show(index + 1);
        if (index !== last) schedule();
      }, 2600 / pace);
    }
    function toggle() {
      if (timer) { stop(); return; }
      if (index === last) show(0);
      else show(index + 1);
      if (index === last) return;
      play.textContent = "暂停";
      figure.dataset.playing = "true";
      schedule();
    }
    seek.oninput = () => go(seek.valueAsNumber);
    figure.onkeydown = e => {
      if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.target === seek) return;
      if (e.key === "ArrowLeft") go(index - 1);
      else if (e.key === "ArrowRight") go(index + 1);
      else if (e.key === "Home") go(0);
      else if (e.key === "End") go(last);
      else if (e.key === " " && e.target === figure && !e.repeat) toggle();
      else return;
      e.preventDefault();
    };
    document.addEventListener("visibilitychange", () => { if (document.hidden) stop(); });
    new IntersectionObserver(([entry]) => { if (!entry.isIntersecting) stop(); }).observe(figure);
    go(0);
    return { editing(on) {
      stop();
      layout.hidden = viewButton.hidden = on;
      if (!on) go(0);
    } };
  }
  root.PYTrace = { mount };
})(globalThis);
