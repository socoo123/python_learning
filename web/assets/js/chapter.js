(function (root) {
  "use strict";
  const { h } = root.PYDom;
  const state = root.PYLearnState;
  const chapter = JSON.parse(document.getElementById("chapter-data").textContent);
  const nav = JSON.parse(document.getElementById("chapter-nav").textContent);
  const course = Boolean(chapter.dir);
  const project = chapter.track === "labs";
  const shortUrl = `${chapter.id}.html`;
  const fullUrl = `${chapter.id}-full.html`;
  const groupUrl = `../modules/${chapter.moduleId}.html` + (chapter.track === "walkthrough" ? "#guides" : "");
  const prefix = course ? "Ch" : project ? "Lab " : "导读 ";
  const column = h("div", { class: "page-stack" });
  const breadcrumb = h("nav", { class: "breadcrumb", "aria-label": "当前位置" }, [
    h("a", { href: groupUrl, text: chapter.moduleTitle }),
    h("span", { class: "sep", text: "/" }),
    h("span", { text: prefix + chapter.num }),
  ]);
  if (course) {
    breadcrumb.append(h("a", {
      class: "edition", href: chapter.full ? shortUrl : fullUrl,
      text: chapter.full ? "返回精简版" : "展开原讲义",
    }));
  }
  column.append(breadcrumb, h("h1", { text: chapter.title }));
  if (chapter.full) column.append(h("p", { class: "edition-note", text: "原讲义保留完整推导、Java 对照和原题。练习按需选择；要查看实测输出或编辑代码，请返回精简版。" }));

  // 原讲义小节逐条可达：字典没有收录的进阶知识也能按原章号找到。
  if (chapter.knowledge?.length) {
    const items = chapter.knowledge.map(s => h("li", {}, [h("a", {
      text: s.heading.replace(/[(（]对应[：:].*$/, "").replace(/[🟡🔴🟢⚠️]/gu, "").trim(),
      href: `${fullUrl}#${s.id}`,
    })]));
    column.append(h("details", { class: "knowledge" }, [
      h("summary", { text: `全部知识点 · ${items.length} 个原文小节` }), h("ol", {}, items),
    ]));
  }

  const article = h("article");
  root.PYMarkdown.renderMarkdown(article, chapter.tutorialMd, chapter.toc.map(s => s.id));
  if (course && !chapter.full) {
    let inTable = false, row = 0;
    for (const element of article.children) {
      if (element.tagName === "H2") inTable = element.textContent.startsWith("速查");
      if (inTable && element.tagName === "TABLE") {
        element.classList.add("lookup-grid");
        element.querySelectorAll("tbody tr").forEach(tr => { tr.id = `api-${++row}`; });
      }
    }
  }
  root.PYSnippets.attach(article, chapter.examples);
  column.append(article);

  if (course) {
    const dir = `${chapter.dir}/${chapter.id}`;
    const extra = chapter.extra ? ` --extra ${chapter.extra}` : "";
    const exercise = h("details", { class: "flashcards", id: "assignment" }, [
      h("summary", { text: "选练 · 原题库与本地命令" }),
      h("p", { text: "不必清空整章题库。挑一道相关题，写完后用 -k 指定对应测试名。" }),
      h("code", { text: `${dir}/${chapter.id}_assignment.py` }),
      h("pre", {}, [h("code", { text: `uv run${extra} pytest ${dir}/test_${chapter.id}_assignment.py` })]),
    ]);
    root.PYSnippets.attach(exercise, []);
    column.append(exercise);
    const projectForChapter = { ch18: "shipping", ch19: "shipping", ch16: "exam", ch20: "exam",
      ch29: "evidence", ch31: "evidence", ch32: "approval", ch33: "approval" };
    const lab = root.PY_LEARN.index.projects.chapters.find(p => p.id === `lab-${projectForChapter[chapter.id]}`);
    if (lab) exercise.append(h("p", {}, [h("a", { class: "edition", href: lab.id + ".html", text: `相关实战：${lab.title}` })]));
  } else if (project) {
    // 任务书中的先修章号直接回到教材，代码块保持原样，方便复制。
    for (const p of article.querySelectorAll("p")) {
      if (!p.textContent.startsWith("先修")) continue;
      for (const node of Array.from(p.childNodes)) {
        if (node.nodeType !== Node.TEXT_NODE) continue;
        const parts = node.textContent.split(/(Ch\d\d)/);
        node.replaceWith(...parts.map((part, i) => i % 2 ? h("a", { href: part.toLowerCase() + ".html", text: part }) : part));
      }
    }
  }
  if (chapter.reviewMd) {
    const body = h("div");
    const review = h("details", { class: "flashcards", id: "review" }, [
      h("summary", { text: course ? "复习卡 · 先回忆再对照" : "复盘与取舍" }), body,
    ]);
    // 原复习卡只在展开时渲染，首屏不加载对应的代码和图。
    review.addEventListener("toggle", () => {
      if (!review.open || body.childElementCount) return;
      root.PYMarkdown.renderMarkdown(body, chapter.reviewMd);
      root.PYSnippets.attach(body, []);
      fixLinks(body);
    });
    column.append(review);
  }
  function fixLinks(container) {
    for (const link of container.querySelectorAll("a[href]")) {
      const href = link.getAttribute("href");
      if (href === "./full.md" || href === "full.md") link.href = fullUrl;
      else if (href.endsWith("_assignment.py")) link.href = "#assignment";
      else if (href.endsWith("review.md") || href === "../../REVIEW.md") link.href = "#review";
      else if (href === "../../labs/ch08.md") link.href = "guide08.html";
      else if (href === "./tutorial.md") link.href = shortUrl;
    }
  }
  fixLinks(article);

  const check = h("input", { type: "checkbox" });
  check.checked = state.isComplete(chapter.id);
  check.onchange = () => state.setChapterComplete(chapter.id, check.checked);
  column.append(h("div", { class: "complete-card" }, [h("label", {}, [check,
    h("span", { text: course ? "已读这一章" : project ? "已通过个人实现验收" : "已读这节导读" }),
  ])]));
  const pager = h("nav", { class: "prevnext", "aria-label": "相邻内容" });
  for (const [name, item] of [["prev", nav.prev], ["next", nav.next]]) {
    const next = name === "next";
    const label = next ? "下一篇" : "上一篇";
    const suffix = chapter.full ? "-full" : "";
    if (item) {
      pager.append(h("a", { class: next ? "pn-next" : "", href: `${item.id}${suffix}.html` }, [
        h("span", { class: "pn-label", text: `${label} · ${prefix}${item.num}` }),
        h("span", { class: "pn-title", text: item.title }),
      ]));
    } else pager.append(h("a", { class: next ? "pn-next" : "", href: course ? "../index.html" : groupUrl, text: course ? "返回教材目录" : "返回实战 Lab" }));
  }
  column.append(pager);

  const sections = Array.from(article.querySelectorAll("h2[id], [data-trace-title]"));
  const links = sections.map(section => {
    const demo = section.dataset.traceTitle;
    const title = demo ? `演示：${demo}` :
      section.textContent.replace(/[(（]对应[：:].*$/, "").replace(/[🟡🔴🟢⚠️]/gu, "").trim();
    return h("a", { href: "#" + section.id, class: demo ? "toc-trace" : null, text: title });
  });
  const toc = h("nav", { class: "chapter-toc", "aria-label": "本页目录" }, [
    h("div", { class: "chapter-toc-label" }, [
      h("span", { text: "本页目录" }), h("a", { href: "#page-root", text: "回到顶部" }),
    ]),
    h("ol", {}, links.map(link => h("li", {}, [link]))),
  ]);
  if (course) toc.append(h("a", { href: `../modules/reference.html?module=${chapter.moduleId}`, text: "查本模块函数" }));
  const layout = h("div", { class: "chapter-layout" }, [column, toc]);
  document.getElementById("page-root").append(layout);

  // 按实际标题位置同步目录。长章只滚动目录内部，不让选中项把正文拉走。
  const header = document.querySelector(".topbar");
  let active, frame;
  function followReading() {
    frame = 0;
    const line = header.getBoundingClientRect().bottom + 56;
    const atEnd = window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 1;
    let i = sections.length - 1;
    while (i > 0 && (!sections[i].offsetHeight || (!atEnd && sections[i].getBoundingClientRect().top > line))) i--;
    if (active === links[i]) return;
    active?.removeAttribute("aria-current");
    active = links[i];
    if (!active) return;
    active.setAttribute("aria-current", "location");
    const y = active.offsetTop;
    if (y < toc.scrollTop || y + active.offsetHeight > toc.scrollTop + toc.clientHeight) {
      toc.scrollTop = y - toc.clientHeight / 2;
    }
  }
  function scheduleReading() {
    if (!frame) frame = requestAnimationFrame(followReading);
  }
  root.addEventListener("scroll", scheduleReading, { passive: true });
  new ResizeObserver(scheduleReading).observe(column);

  function anchor() {
    let target = document.getElementById(location.hash.slice(1));
    if (!target) return;
    if (target.tagName === "DETAILS") target.open = true;
    // 编辑或只看代码时没有可见画布，跳到包含“还原 / 显示图解”的工具栏，不清空输入。
    if (target.dataset.traceTitle && !target.offsetHeight) target = target.closest(".snippet");
    target.scrollIntoView({ block: "start" });
  }
  toc.addEventListener("click", e => {
    if (e.target.hash === location.hash && location.hash) anchor();
  });
  root.addEventListener("hashchange", anchor);
  if (location.hash) anchor();
})(globalThis);
