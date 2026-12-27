(function (root) {
  "use strict";
  const { h } = root.PYDom;
  const { projects, walkthrough } = root.PY_LEARN.index;
  const mount = document.getElementById("page-root");
  const summaries = {
    "lab-shipping": "接收物流回调，处理乱序、重放和冲突，防止客服报错包裹状态。",
    "lab-exam": "让两位老师同时批改。检查交卷时间、抢批冲突和成绩发布边界。",
    "lab-evidence": "让知识库按租户和版本检索，验证答案引用，区分召回失败和该拒答的请求。",
    "lab-approval": "给事故助手增加需要人工批准的写工具，处理进程重启和重复执行。",
  };
  mount.append(h("header", { class: "overview" }, [
    h("h1", { text: projects.title }), h("p", { text: projects.subtitle }),
    h("p", { text: "四个项目任选。浏览器看任务，在本机 labs/work/ 写实现。初版只满足部分需求，先看没通过的用例。" }),
  ]));
  for (const ch of projects.chapters) {
    const url = "../chapters/" + ch.id + ".html";
    mount.append(h("section", { class: "project" }, [
      h("h2", {}, [h("a", { href: url, text: ch.title })]),
      h("p", { text: summaries[ch.id] }),
      h("code", { text: "uv run python -m labs.workshop start " + ch.id.slice(4) }),
      h("a", { class: "project-open", href: url, text: root.PYLearnState.isComplete(ch.id) ? "重看任务" : "查看任务与验收" }),
    ]));
  }
  const guides = h("details", { class: "flashcards guide-list", id: "guides" }, [
    h("summary", { text: walkthrough.title + "（8 节选读）" }), h("p", { text: walkthrough.subtitle }),
  ]);
  for (const ch of walkthrough.chapters) {
    guides.append(h("a", { href: "../chapters/" + ch.id + ".html", text: ch.num + "　" + ch.title }));
  }
  if (location.hash === "#guides") guides.open = true;
  mount.append(guides);
})(globalThis);
