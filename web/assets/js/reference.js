(function (root) {
  "use strict";
  const { h } = root.PYDom;
  const mount = document.getElementById("page-root");
  const modules = root.PY_LEARN.index.modules;
  const byChapter = new Map();
  const query = new URLSearchParams(location.search);
  const input = h("input", { type: "search", "aria-label": "查函数或用途", placeholder: "例如 sorted、分组、跨时区、令牌", value: query.get("q") || "" });
  const scope = h("select", { "aria-label": "选择模块" }, [h("option", { value: "", text: "全部模块" })]);
  for (const m of modules) {
    scope.append(h("option", { value: m.id, text: m.title }));
    for (const ch of m.chapters) byChapter.set(ch.id, { ...ch, group: m.id });
  }
  if (modules.some(m => m.id === query.get("module"))) scope.value = query.get("module");
  const clear = h("button", { type: "button", text: "清空", onclick() {
    input.value = scope.value = "";
    filter();
    input.focus();
  } });
  const stats = h("p", { class: "result-info", role: "status" });
  const tbody = h("tbody");
  const labels = ["写法", "解决什么问题", "例子或边界", "章节"];
  const table = h("table", { class: "reference-table" }, [
    h("thead", {}, [h("tr", {}, labels.map(text => h("th", { scope: "col", text })))]), tbody,
  ]);
  const more = h("button", { type: "button", class: "load-more", text: "再显示 50 条", onclick: displayPage });
  mount.append(h("header", { class: "dictionary-header" }, [
    h("h1", { text: "函数速查" }),
    h("p", { text: "按写法或中文用途查找，多个词用空格分隔。点写法回到教材中的对应行。" }),
    h("div", { class: "lookup", role: "search" }, [input, scope, clear]), stats,
  ]), table, more);

  const { entries, topics } = JSON.parse(document.getElementById("reference-data").textContent);
  const topicLabel = h("summary");
  const topicList = h("ol");
  const related = h("details", { class: "knowledge related" }, [topicLabel, topicList]);
  table.before(related);
  const data = entries.map(entry => {
    const chapter = byChapter.get(entry.chapter);
    const expression = entry.cells[0].toLowerCase();
    const text = entry.cells.join(" ").toLowerCase();
    const section = entry.section.toLowerCase();
    return { ...entry, chapter, expression, text, section, search: `${text} ${section} ${chapter.id} ${chapter.title.toLowerCase()}` };
  });
  let matches = [], shown;
  function displayPage() {
    const batch = document.createDocumentFragment();
    for (const { chapter, anchor, cells } of matches.slice(shown, shown + 50)) {
      const url = "../chapters/" + chapter.id + ".html";
      const link = h("a", { href: url + "#" + anchor }, [h("code", { text: cells[0] })]);
      const title = h("a", { href: url, text: "Ch" + chapter.num, title: chapter.title });
      batch.append(h("tr", {}, [h("td", {}, [link]), h("td", { text: cells[1] }), h("td", { text: cells[2] }), h("td", {}, [title])]));
      shown++;
    }
    tbody.append(batch);
    table.hidden = !matches.length;
    more.hidden = shown >= matches.length;
    stats.textContent = matches.length ? `找到 ${matches.length} 条写法，已显示 ${shown} 条` :
      related.hidden ? "没有匹配项。试试更短的词，或清空模块筛选。" : "精简表没有直接匹配，可查看下方原讲义。";
  }
  function filter() {
    const q = input.value.trim().toLowerCase();
    const terms = q.replace(/\(\)$/g, "").split(/\s+/);
    // 读者常按类名查询 list.append，而表格用的是实际变量 a.append。
    matches = data.filter(e => (!scope.value || e.chapter.group === scope.value) && terms.every(term => {
      if (e.search.includes(term)) return true;
      const dot = term.lastIndexOf(".");
      return dot > 0 && e.section.includes(term.slice(0, dot)) && e.expression.includes(term.slice(dot) + "(");
    }));
    if (q) {
      const rank = e => e.expression.startsWith(q) ? 0 : e.expression.includes(q) ? 1 : e.text.includes(q) ? 2 : 3;
      matches.sort((a, b) => rank(a) - rank(b));
    }
    const found = topics.filter(t => (!scope.value || byChapter.get(t.chapter).group === scope.value) &&
      terms.every(term => t.heading.toLowerCase().includes(term) || t.chapter === term));
    related.hidden = !found.length;
    related.open = found.length > 0 && !matches.length;
    topicLabel.textContent = `原讲义小节 · ${found.length} 条`;
    topicList.replaceChildren();
    function listTopics() {
      if (!related.open || topicList.childElementCount) return;
      for (const t of found) {
        const href = `../chapters/${t.chapter}-full.html#${t.id}`;
        topicList.append(h("li", {}, [h("a", { href, text: t.heading })]));
      }
    }
    related.ontoggle = listTopics;
    listTopics();
    if (location.protocol !== "file:") {
      const url = new URL(location.href);
      url.search = "";
      if (q) url.searchParams.set("q", input.value.trim());
      if (scope.value) url.searchParams.set("module", scope.value);
      history.replaceState(null, "", url);
    }
    shown = 0;
    tbody.replaceChildren();
    displayPage();
  }
  input.addEventListener("input", filter);
  scope.addEventListener("change", filter);
  filter();
})(globalThis);
