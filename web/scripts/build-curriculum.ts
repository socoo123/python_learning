/** 教材和实验分开编目。只读仓库 Markdown；单独分发 web/ 可直接复用已烘焙的内容。 */
import { existsSync, mkdirSync, readdirSync, readFileSync, unlinkSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";

const { lexer } = require("../assets/js/vendor/marked.umd.js");
const root = resolve(import.meta.dir, "../..");
const content = join(root, "web/src/content");
const chapters = join(content, "chapters");
const read = (file: string) => readFileSync(file, "utf8").trim();
const save = (file: string, data: unknown) => writeFileSync(file, JSON.stringify(data, null, 2) + "\n");

type Summary = { id: string; num: string; title: string };
type Track = { id: string; title: string; subtitle: string; chapters: Summary[] };
export type Index = { modules: Track[]; projects: Track; walkthrough: Track };
export type Example = { output: string; browser: boolean };
type Text = { tutorialMd: string; toc: { id: string; heading: string }[] };
export type Chapter = Summary & Text & {
  reviewMd: string;
  dir?: string;
  extra?: string;
  original?: Text;
  examples?: Example[];
};

type Token = {
  type: string; depth: number; text: string; lang?: string;
  rows: { text: string }[][];
};
const modules = [
  { dir: "01_python_core", title: "Python 语言核心", subtitle: "容器、迭代、函数、对象、异常和类型", start: 1, end: 7 },
  { dir: "02_stdlib", title: "标准库与数据处理", subtitle: "集合工具、正则、时间、文件格式和日志", start: 8, end: 12 },
  { dir: "03_web_framework", title: "Web 服务与 FastAPI", subtitle: "从 HTTP 客户端到鉴权、数据库、测试和部署", start: 13, end: 22, extra: "web" },
  { dir: "04_devops_scripts", title: "运维与自动化", subtitle: "文件、进程、命令行、告警和巡检", start: 23, end: 27, extra: "devops" },
  { dir: "05_ai_framework", title: "AI 应用与 Agent", subtitle: "模型 API、结构化输出、检索、工具调用和流式服务", start: 28, end: 33 },
];
const two = (n: number) => String(n).padStart(2, "0");

function parseText(markdown: string, prefix = "sec", tokens?: Token[]): Text {
  const tutorialMd = markdown.replace(/^# .+\n/, "").trim();
  tokens ??= lexer(tutorialMd) as Token[];
  const toc = tokens.filter(t => t.type === "heading" && t.depth === 2).map((t, i) => ({
    id: `${prefix}-${i + 1}`, heading: plain(t.text),
  }));
  return { tutorialMd, toc };
}

function plain(text: string): string {
  return text.replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").replace(/\*\*([^*]+)\*\*/g, "$1")
    .replaceAll("`", "").replace(/<br\s*\/?>/gi, " ").trim();
}

function lab(id: string, n: number, file: string): Chapter {
  const [main, reviewMd = ""] = read(file).split(/^## 复盘\s*$/m);
  const title = main.split("\n", 1)[0].replace(/^# (?:Lab \d+ · )?/, "");
  return { id, num: two(n), title, ...parseText(main), reviewMd: reviewMd.trim() };
}

/** 只在显式要求时执行本仓库已审阅的教材示例。普通构建不执行任何课程代码。 */
function capture(code: Record<string, string>): Record<string, Example> {
  const proc = Bun.spawnSync({
    cmd: ["uv", "run", "--locked", "--extra", "web", "--extra", "devops", "--extra", "handbook",
      "python", join(import.meta.dir, "capture-examples.py")],
    cwd: root,
    stdin: Buffer.from(JSON.stringify(code)),
    stderr: "inherit",
  });
  if (proc.exitCode !== 0) throw Error("示例执行失败，未覆盖课程数据");
  return JSON.parse(proc.stdout.toString());
}

function buildCurriculum() {
  if (!existsSync(join(root, modules[0].dir))) {
    console.log("[content] 独立分发，使用已有课程数据。");
    return;
  }
  const pages: Chapter[] = [];
  const entries: { chapter: string; anchor: string; section: string; cells: string[] }[] = [];
  const examples: Record<string, string> = {};
  const topics: { chapter: string; id: string; heading: string }[] = [];
  function register(page: Chapter): Summary {
    pages.push(page);
    const { id, title, num } = page;
    return { id, title, num };
  }
  const tracks = modules.map(({ dir, title, subtitle, start, end, extra }, i) => {
    const chapters: Summary[] = [];
    for (let n = start; n <= end; n++) {
      const num = two(n), id = `ch${num}`;
      const folder = join(root, dir, id);
      const short = read(join(folder, "tutorial.md"));
      const name = short.match(/^# Ch(\d+) · (.+)$/m);
      if (!name || name[1] !== num) throw Error(`${id} 标题或章号不匹配`);
      const tokens: Token[] = lexer(short);
      const text = parseText(short, "sec", tokens);
      const original = parseText(read(join(folder, "full.md")), "full");
      for (const section of original.toc) {
        if (section.heading.startsWith("§")) topics.push({ chapter: id, ...section });
      }
      const reviewMd = read(join(folder, "review.md"));
      let section = "", row = 0, example = 0;
      for (const token of tokens) {
        if (token.type === "heading" && token.depth === 2) section = plain(token.text);
        if (section.startsWith("速查") && token.type === "table") {
          for (const cells of token.rows) {
            if (cells.length !== 3 || cells.some(c => !c.text.trim())) throw Error(`${id} 速查行应为三列：${JSON.stringify(cells)}`);
            entries.push({ chapter: id, anchor: `api-${++row}`, section, cells: cells.map(c => plain(c.text)) });
          }
        }
        if (token.type === "code" && token.lang === "python") {
          examples[`${id}-${++example}`] = token.text;
        }
      }
      if (!row || !example) throw Error(`${id} 需要速查表和 Python 示例`);
      chapters.push(register({ id, num, title: name[2], ...text, reviewMd, dir, original,
        extra: n === 30 ? "handbook" : extra }));
    }
    return { id: `m${i + 1}`, title, subtitle, chapters };
  });
  const projects: Track = {
    id: "labs", title: "实战 Lab", subtitle: "从能运行的初版接手需求，自己改代码，用验收测试与参考版对照。",
    chapters: ["shipping", "exam", "evidence", "approval"].map((slug, i) =>
      register(lab(`lab-${slug}`, i + 1, join(root, "labs/projects", slug, "brief.md")))),
  };
  const walkthrough: Track = {
    id: "walkthrough", title: "订单助手导读", subtitle: "同一个项目的八个观察点，可按需跳读，不是必修练习。",
    chapters: Array.from({ length: 8 }, (_, i) => register(lab(`guide${two(i + 1)}`, i + 1,
      join(root, `labs/ch${two(i + 1)}.md`)))),
  };

  const resultsFile = join(content, "examples.json");
  const digest = Bun.hash(JSON.stringify(examples)).toString(16);
  if (process.argv.includes("--examples")) {
    const results = capture(examples);
    mkdirSync(content, { recursive: true });
    save(resultsFile, { digest, results });
  }
  const cache = existsSync(resultsFile) && JSON.parse(read(resultsFile));
  if (cache.digest !== digest) throw Error("Python 示例已变化。审阅后运行 bun run examples 重新采集输出和生成网页。");
  mkdirSync(chapters, { recursive: true });
  const keep = new Set<string>();
  for (const page of pages) {
    const file = `${page.id}.json`;
    keep.add(file);
    save(join(chapters, file), page);
  }
  save(join(content, "index.json"), { modules: tracks, projects, walkthrough });
  save(join(content, "reference.json"), { entries, topics });
  for (const file of readdirSync(chapters)) {
    if (/^(ch\d+|guide\d+|lab-[\w-]+)\.json$/.test(file) && !keep.has(file)) unlinkSync(join(chapters, file));
  }
  console.log(`[content] ${tracks.length} 个模块，${topics.length} 个原文小节，${entries.length} 条速查，${Object.keys(examples).length} 个示例，${projects.chapters.length} 个实战项目`);
}

if (import.meta.main) buildCurriculum();
