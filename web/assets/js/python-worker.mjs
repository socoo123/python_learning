/* 每次用户运行都启用独立的解释器，不在主线程执行，也不提交到后端。 */
import { loadPyodide } from "./vendor/pyodide/pyodide.mjs";

self.onmessage = async ({ data: source }) => {
  const maxChars = 16000;
  let output = "";
  function write(line) {
    if (output.length < maxChars) output += line.slice(0, maxChars - output.length) + "\n";
  }
  try {
    const py = await loadPyodide({
      indexURL: new URL("./vendor/pyodide/", import.meta.url).href,
      stdout: write, stderr: write,
    });
    self.postMessage({ started: true });
    // 像交互解释器一样也能查看最后一个表达式。整段只执行一次。
    const value = py.runPython(source);
    if (value !== undefined) write(String(value));
    if (output.length >= maxChars) output += "\n输出过长，已截断。";
    // 与本机采集器的文本模式一致，CSV 的 CRLF 在输出框中显示为一次换行。
    self.postMessage({ output: output.replace(/\r\n?/g, "\n").replace(/\n+$/, "") || "执行成功，没有打印内容。" });
  } catch (error) {
    self.postMessage({ error: (output + error.message).slice(-maxChars) });
  }
};
