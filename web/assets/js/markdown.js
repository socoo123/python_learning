/** GFM 负责结构，章节页只给真正的二级标题和速查行建立锚点。 */
(function (root) {
  "use strict";

  function renderMarkdown(container, mdText, headingIds) {
    container.className = "tutorial";
    container.innerHTML = root.marked.parse(mdText || "", { gfm: true, breaks: false });
    container.querySelectorAll("thead th").forEach(th => { th.scope = "col"; });
    if (headingIds) container.querySelectorAll("h2").forEach((heading, i) => { heading.id = headingIds[i]; });

    const hljs = root.hljs;
    for (const el of container.querySelectorAll("pre > code")) {
      const language = /language-([\w+-]+)/.exec(el.className)?.[1];
      if (hljs.getLanguage(language || "text")) {
        el.innerHTML = hljs.highlight(el.textContent, { language: language || "text", ignoreIllegals: true }).value;
      }
    }
  }
  root.PYMarkdown = { renderMarkdown };
})(globalThis);
