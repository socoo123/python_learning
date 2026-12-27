/** 插图随站点提交。浏览器和只改文字的构建不依赖 D2。 */
import { mkdirSync, readdirSync } from "node:fs";
import { resolve } from "node:path";

const web = resolve(import.meta.dir, "..");
const source = resolve(web, "diagrams");
const target = resolve(web, "assets/diagrams");
const names = process.argv.slice(2);
const files = names.length ? names.map(name => `${name}.d2`) : readdirSync(source).filter(name => name.endsWith(".d2"));
mkdirSync(target, { recursive: true });
for (const file of files) {
  const result = Bun.spawnSync({
    cmd: ["d2", "--scale=1", "--omit-version", file, "-"], cwd: source,
  });
  if (result.exitCode !== 0) throw Error(`${file}: ${result.stderr}`);
  await Bun.write(resolve(target, file.replace(/\.d2$/, ".svg")), result.stdout);
}
console.log(`D2：已输出 ${files.length} 幅 SVG。`);
