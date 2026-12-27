(function (root) {
  "use strict";
  const { h } = root.PYDom;
  const online = location.protocol === "https:" || location.protocol === "http:";
  let cancelActive;

  async function copy(text, button) {
    try {
      await navigator.clipboard.writeText(text);
      button.textContent = "已复制";
    } catch {
      const temp = h("textarea", { class: "copy-buffer" });
      temp.value = text;
      document.body.append(temp);
      temp.select();
      button.textContent = document.execCommand("copy") ? "已复制" : "请手动复制";
      temp.remove();
      button.focus();
    }
    setTimeout(() => { button.textContent = "复制"; }, 1800);
  }

  function makeSnippet(pre, example) {
    const code = pre.querySelector("code");
    const source = code.textContent.replace(/\n$/, "");
    const panel = h("div", { class: "snippet" });
    const copyButton = h("button", { type: "button", text: "复制" });
    const toolbar = h("div", { class: "snippet-tools" });
    let editor;
    copyButton.onclick = () => copy(editor ? editor.value : source, copyButton);
    pre.before(panel);
    if (!example) {
      panel.classList.add("simple");
      panel.append(pre, copyButton);
      return;
    }
    const runnable = online && example.browser;
    toolbar.append(h("span", { text: runnable ? "Python" : "Python · 本机示例" }), copyButton);
    const label = h("div", { class: "output-label", text: "示例输出 · 已验证" });
    const output = h("pre", { text: example.output });
    const result = h("div", { class: "output", role: "status" }, [label, output]);
    panel.append(toolbar, pre, result);
    const trace = root.PYTrace?.mount(panel, pre, toolbar, source);
    if (!runnable) return;

    const edit = h("button", { type: "button", text: "编辑" });
    const reset = h("button", { type: "button", text: "还原", hidden: true });
    const run = h("button", { type: "button", class: "run", text: "运行" });
    toolbar.append(edit, reset, run);
    edit.onclick = () => {
      trace?.editing(true);
      editor = h("textarea", { class: "source-editor", "aria-label": "编辑 Python 示例", spellcheck: "false", wrap: "soft" });
      editor.value = source;
      editor.oninput = () => {
        resizeEditor();
        if (stop) stop();
        label.textContent = "代码已修改，请重新运行";
        result.classList.remove("failed");
        output.textContent = "";
      };
      pre.hidden = edit.hidden = true;
      reset.hidden = false;
      result.before(editor);
      resizeEditor();
      if (!CSS.supports("field-sizing", "content")) {
        editorObserver = new ResizeObserver(([{ contentRect }]) => {
          if (contentRect.width !== editorWidth) {
            editorWidth = contentRect.width;
            resizeEditor();
          }
        });
        editorObserver.observe(panel);
      }
      editor.focus({ preventScroll: true });
    };
    let editorObserver, editorWidth;
    function resizeEditor() {
      if (CSS.supports("field-sizing", "content")) return;
      editor.style.height = "auto";
      editor.style.height = editor.scrollHeight + "px";
    }
    reset.onclick = () => {
      editorObserver?.disconnect();
      if (stop) stop();
      editor.remove();
      editor = null;
      pre.hidden = edit.hidden = false;
      reset.hidden = true;
      trace?.editing(false);
      result.classList.remove("failed");
      label.textContent = "示例输出 · 已验证";
      output.textContent = example.output;
      edit.focus();
    };
    let stop;
    run.onclick = () => {
      if (stop) { stop(); return; }
      if (cancelActive) cancelActive();
      let worker, timeout;
      function finish(title, text, failed = false) {
        worker?.terminate();
        clearTimeout(timeout);
        run.textContent = "运行";
        stop = cancelActive = undefined;
        label.textContent = title;
        output.textContent = text;
        result.classList.toggle("failed", failed);
      }
      stop = cancelActive = () => finish("已停止", "可修改后再次运行。");
      label.textContent = "正在加载浏览器 Python…";
      output.textContent = "";
      result.classList.remove("failed");
      run.textContent = "停止";
      try {
        worker = new Worker(root.SITE_ROOT + "assets/js/python-worker.mjs", { type: "module" });
      } catch (error) {
        finish("无法启动解释器", error.message, true);
        return;
      }
      timeout = setTimeout(() => finish("加载超时", "请检查本地站点或网络后重试。", true), 45000);
      worker.onmessage = ({ data }) => {
        if (data.started) {
          clearTimeout(timeout);
          label.textContent = "正在运行…";
          timeout = setTimeout(() => finish("已停止", "执行超过 8 秒，请检查循环。", true), 8000);
        } else if (data.error) finish("运行出错", data.error, true);
        else finish("本次运行结果", data.output);
      };
      worker.onerror = () => finish("解释器加载失败", "请检查站点资源，或在本机运行。", true);
      worker.postMessage(editor ? editor.value : source);
    };
  }

  function attach(tutorial, examples) {
    let i = 0;
    for (const pre of tutorial.querySelectorAll("pre")) {
      if (!pre.querySelector("code")) continue;
      const example = pre.querySelector("code.language-python") ? examples[i++] : undefined;
      makeSnippet(pre, example);
    }
    if (examples.some(e => e.browser)) {
      const text = online ? "可编辑的代码在浏览器单独运行，每次从头开始。只运行你信任的代码。" : "此处显示实测输出。要编辑运行，请双击 web/启动学习站.command 打开本地站。";
      tutorial.querySelector(".snippet:not(.simple)")?.before(h("p", { class: "run-note", text }));
    }
  }
  root.PYSnippets = { attach };
})(globalThis);
