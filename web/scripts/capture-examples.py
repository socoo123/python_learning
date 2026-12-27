"""对已审阅的短版教材示例逐段取实测输出。仅由 bun run examples 显式调用。"""

import ast
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory

# 仅将浏览器核心运行时能独立执行的示例交给用户编辑，无需在线安装依赖。
BROWSER_MODULES = {
    "__future__", "abc", "collections", "contextlib", "csv", "dataclasses", "datetime",
    "decimal", "enum", "functools", "heapq", "io", "itertools", "json", "logging", "math",
    "operator", "os", "pathlib", "re", "shutil", "statistics", "string", "sys", "tempfile",
    "textwrap", "time", "typing", "unicodedata", "urllib", "uuid",
}


def capture(item: tuple[str, str]) -> tuple[str, dict]:
    key, source = item
    modules = set()
    for node in ast.walk(ast.parse(source, filename=key)):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split('.')[0] for alias in node.names)
        if isinstance(node, ast.ImportFrom):
            modules.add((node.module or '').split('.')[0])
    # 独立进程避免日志配置、全局状态或示例同名函数互相影响；不继承开发机密钥。
    with TemporaryDirectory() as directory:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", source], cwd=directory, text=True, timeout=20,
            capture_output=True, env={"PATH": os.environ["PATH"], "HOME": directory, "TZ": "UTC"},
        )
    if proc.returncode:
        raise RuntimeError(f"{key} 运行失败：\n{proc.stderr}")
    output = proc.stdout.rstrip("\n")
    if not output:
        raise ValueError(f"{key} 没有输出，请在示例中打印要观察的值。")
    return key, {"output": output, "browser": modules <= BROWSER_MODULES}


if __name__ == "__main__":
    examples = json.load(sys.stdin)
    with ThreadPoolExecutor(max_workers=4) as pool:
        json.dump(dict(pool.map(capture, examples.items())), sys.stdout, ensure_ascii=False)
