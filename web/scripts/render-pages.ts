/** 从已提交的 JSON 生成相对路径静态站。只刷新单章：bun run render --chapter ch07。 */
import { existsSync, mkdirSync, readFileSync, readdirSync, unlinkSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import type { Chapter, Example, Index } from "./build-curriculum";

const root = resolve(import.meta.dir, "..");
const read = (file: string) => JSON.parse(readFileSync(join(root, "src/content", `${file}.json`), "utf8"));
const index: Index = read("index");
const examples: Record<string, Example> = read("examples").results;
const args = process.argv.slice(2);
const only = args.includes("--chapter") ? args[args.indexOf("--chapter") + 1] : args.find(v => v.startsWith("--chapter="))?.split("=")[1];
const keep = new Set<string>();
let changed = 0;

function emit(file: string, text: string) {
  keep.add(file);
  const path = join(root, file);
  if (existsSync(path) && readFileSync(path, "utf8") === text) return;
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, text);
  changed++;
}
function json(value: unknown) { return JSON.stringify(value).replaceAll("<", "\\u003c"); }
function embed(id: string, value: unknown) {
  return `<script type="application/json" id="${id}">${json(value)}</script>`;
}
// Markdown 里的相对路径同时供仓库阅读。预留原始宽高，深链定位不必等待插图下载。
function figures(text: string) {
  return text.replace(/^!\[(.+)\]\((?:\.\.\/)+web\/assets\/diagrams\/([\w-]+\.svg)\)$/gm, (_, caption, name) => {
    const svg = readFileSync(join(root, "assets/diagrams", name), "utf8");
    const view = svg.match(/viewBox="[^"]*? ([\d.]+) ([\d.]+)"/);
    if (!view) throw Error(`${name} 没有 viewBox，请重新生成插图`);
    const message = caption.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
    return `<figure class="study-figure"><img src="../assets/diagrams/${name}" width="${view[1]}" height="${view[2]}" alt=""><figcaption>${message}</figcaption></figure>`;
  });
}
function page(file: string, title: string, script: string, data = "", moduleId = "", demo = "") {
  const base = file === "index.html" ? "./" : "../";
  const scripts = ["data", "dom", "learner-state", "app-common"];
  if (script === "chapter") scripts.push("vendor/marked.umd", "vendor/hljs.common.min", "markdown", "snippets");
  if (demo) scripts.push("trace", `traces/${demo}`);
  scripts.push(script);
  const active = script === "reference" ? "reference" : script === "labs" || moduleId === "labs" ? "labs" : "index";
  const nav = [["index", "教材", "index.html"], ["reference", "函数速查", "modules/reference.html"], ["labs", "实战 Lab", "modules/labs.html"]];
  const escaped = title.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  emit(file, `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="color-scheme" content="only light">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>${escaped} — Python 工程手册</title>
  <link rel="stylesheet" href="${base}assets/css/style.css">${demo ? `\n  <link rel="stylesheet" href="${base}assets/css/trace.css">` : ""}
  <script>try {
    const z = Number(localStorage.getItem("py-learn:ui-zoom:v1"));
    if (z >= .75 && z <= 1.75) document.documentElement.style.zoom = String(z);
  } catch (e) {}</script>
</head>
<body>
  <header class="topbar"><div class="topbar-inner">
    <a class="brand" href="${base}index.html">Python 工程手册</a>
    <div data-header-progress></div>
    <nav class="topnav" aria-label="主导航">
      ${nav.map(([key, label, url]) => `<a class="nav-link"${active === key ? ' aria-current="page"' : ""} href="${base}${url}">${label}</a>`).join("\n      ")}
    </nav>
    <div class="zoom-control" role="group" aria-label="界面缩放">
      <button type="button" data-zoom="out" aria-label="缩小界面">−</button>
      <button type="button" data-zoom="reset" data-zoom-label aria-label="重置缩放">100%</button>
      <button type="button" data-zoom="in" aria-label="放大界面">+</button>
    </div>
  </div></header>
  <main class="wrap" id="page-root" data-module-id="${moduleId}"></main>
  <footer class="site-footer">进度保存在本机浏览器。<a href="https://docs.python.org/zh-cn/3/" target="_blank" rel="noreferrer">Python 官方文档</a></footer>
  <script>window.SITE_ROOT = "${base}";</script>
  ${data}
  ${scripts.map(s => `<script src="${base}assets/js/${s}.js"></script>`).join("\n  ")}
</body>
</html>
`);
}

if (!only) {
  emit("assets/js/data.js", `/* 课程与项目目录，由 scripts/render-pages.ts 生成。 */\nwindow.PY_LEARN = { index: ${json(index)} };\n`);
  page("index.html", "教材目录", "index");
  for (const m of index.modules) page(`modules/${m.id}.html`, m.title, "module", "", m.id);
  page("modules/reference.html", "函数速查", "reference", embed("reference-data", read("reference")));
  page("modules/labs.html", index.projects.title, "labs");
}

for (const group of [index.modules, [index.projects], [index.walkthrough]]) {
  const sequence = group.flatMap(track => track.chapters.map(summary => ({ track, summary })));
  for (const [i, { track, summary }] of sequence.entries()) {
    if (only && only !== summary.id) continue;
    const { original, ...chapter }: Chapter = read(`chapters/${summary.id}`);
    const subject = original ? track.id : "labs";
    const meta = { moduleId: subject, moduleTitle: track.title, track: track.id };
    const nav = { prev: sequence[i - 1]?.summary, next: sequence[i + 1]?.summary };
    function render(full: boolean) {
      const exampleResults: Example[] = [];
      if (original && !full) {
        for (let n = 1; examples[`${chapter.id}-${n}`]; n++) exampleResults.push(examples[`${chapter.id}-${n}`]);
      }
      const payload = { ...chapter, ...meta, ...(full ? original : {}), full, examples: exampleResults,
        knowledge: full ? undefined : original?.toc.filter(item => item.heading.startsWith("§")) };
      payload.tutorialMd = figures(payload.tutorialMd);
      const demo = !full && existsSync(join(root, "assets/js/traces", chapter.id + ".js")) ? chapter.id : "";
      const label = original ? `Ch${chapter.num}` : `${track.title} ${chapter.num}`;
      page(`chapters/${chapter.id}${full ? "-full" : ""}.html`,
        `${label} · ${chapter.title}${full ? "（原讲义）" : ""}`, "chapter",
        embed("chapter-data", payload) + "\n  " + embed("chapter-nav", nav), subject, demo);
    }
    render(false);
    if (original) render(true);
  }
}
if (only && !keep.size) throw Error(`没有找到 ${only}`);
if (!only) {
  for (const dir of ["modules", "chapters"]) {
    for (const file of readdirSync(join(root, dir))) {
      if (!file.endsWith(".html") || keep.has(`${dir}/${file}`)) continue;
      unlinkSync(join(root, dir, file));
      changed++;
    }
  }
}
console.log(`render-pages: 生成清单 ${keep.size} 项，更新 ${changed} 项`);
