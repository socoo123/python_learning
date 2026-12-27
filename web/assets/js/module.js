/* 模块页：教材章节和本地完成标记。 */
(function (root) {
  "use strict";
  var h = root.PYDom.h;
  var state = root.PYLearnState;
  var mount = document.getElementById("page-root");
  var module = root.PY_LEARN.index.modules.find(function (m) { return m.id === mount.dataset.moduleId; });
  var progress = h("div");
  var list = h("div", { class: "chapter-list" });
  var rows = module.chapters.map(function (ch) {
    var meta = h("span", { class: "chapter-meta" });
    var toggle = h("button", {
      type: "button", class: "complete-toggle-btn", "aria-label": "已读：" + ch.title,
      onclick: function () { state.setChapterComplete(ch.id, !state.isComplete(ch.id)); },
    });
    var row = h("div", { class: "chapter-row" }, [toggle, root.PYDom.lessonLink(ch, meta)]);
    list.appendChild(row);
    return { id: ch.id, row: row, toggle: toggle, meta: meta };
  });
  mount.appendChild(h("div", { class: "page-stack module-page" }, [
    h("nav", { class: "breadcrumb" }, [h("a", { href: "../index.html", text: "返回课程地图" })]),
    h("header", {}, [h("h1", { text: module.title }), h("p", { class: "module-intro", text: module.subtitle })]),
    progress, list,
  ]));
  function refresh() {
    var done = 0;
    rows.forEach(function (r) {
      var learned = state.isComplete(r.id);
      if (learned) done += 1;
      r.row.classList.toggle("learned", learned);
      r.toggle.classList.toggle("on", learned);
      r.toggle.title = learned ? "取消已读" : "标为已读";
      r.toggle.setAttribute("aria-pressed", String(learned));
      r.meta.textContent = learned ? "已读" : "";
    });
    progress.replaceChildren(root.PYDom.progressBarLabeled(done, rows.length, "本模块进度"));
  }
  state.subscribeProgress(refresh);
  refresh();
})(globalThis);
