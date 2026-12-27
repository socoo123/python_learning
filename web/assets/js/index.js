(function (root) {
  "use strict";
  const { h, lessonLink } = root.PYDom;
  const modules = root.PY_LEARN.index.modules;
  const mount = document.getElementById("page-root");
  const state = root.PYLearnState;
  const search = h("form", { class: "lookup", role: "search", action: "modules/reference.html" }, [
    h("input", { type: "search", name: "q", "aria-label": "查函数或用途", placeholder: "输入函数、语法或用途，如 zip、分组、重试" }),
    h("button", { type: "submit", text: "查手册" }),
  ]);
  const examples = h("div", { class: "suggestions" }, [h("span", { text: "常查" })]);
  for (const term of ["dict.get", "groupby", "依赖注入", "超时", "工具调用"]) {
    examples.append(h("a", { text: term, href: "modules/reference.html?q=" + encodeURIComponent(term) }));
  }
  const jump = h("nav", { class: "jump", "aria-label": "跳到模块" });
  const resume = h("a");
  const entries = [];
  mount.append(h("header", { class: "overview" }, [
    h("h1", { text: "Python 从语法到 Agent" }),
    h("p", { text: "按用途查写法，读例题看取舍。每章都有精简版和原讲义，工程实战单独练。" }),
    search, examples,
  ]));
  mount.append(jump);
  for (const [i, m] of modules.entries()) {
    jump.append(h("a", { href: "#" + m.id, text: ["语言核心", "标准库", "Web", "运维", "AI 与 Agent"][i] }));
    const title = h("a", { class: "route-title", href: "modules/" + m.id + ".html", text: m.title });
    const list = h("div", { class: "chapter-list" });
    for (const ch of m.chapters) {
      const meta = h("span", { class: "chapter-meta" });
      const row = h("div", { class: "chapter-row" }, [lessonLink(ch, meta)]);
      entries.push({ row, ch, meta });
      list.append(row);
    }
    mount.append(h("section", { class: "route", id: m.id }, [
      h("div", {}, [h("h2", {}, [title]), h("p", { text: m.subtitle })]), list,
    ]));
  }
  jump.append(resume);
  function refresh() {
    let next;
    for (const { ch, row, meta } of entries) {
      const read = state.isComplete(ch.id);
      row.classList.toggle("learned", read);
      meta.textContent = read ? "已读" : "";
      if (!read && !next) next = ch;
    }
    resume.href = next ? "chapters/" + next.id + ".html" : "modules/labs.html";
    resume.textContent = next ? "接着读 Ch" + next.num : "进入实战 Lab";
  }
  state.subscribeProgress(refresh);
  refresh();
})(globalThis);
