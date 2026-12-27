# Ch23 · 文件系统批量操作：pathlib / shutil 与日志归档

磁盘报警后，值班脚本要搬走大文件。昨晚的 `app.log` 还在归档目录里，今天的同名文件能直接搬吗？用 `pathlib.Path` 表示路径、筛选文件、读取元信息，用 `shutil` 复制或迁移。先确定扫描范围和同名策略，再动磁盘。

![顶层 3 个文件中，a.log 恰好达到 4 B，b.log 因重名留在原处，归档目录连同旧档共 7 B。](../../web/assets/diagrams/ch23.svg)

## 速查：路径、扫描与统计

`from pathlib import Path`。下表用 `d = Path("logs")`、`p = d / "app.1.log"`。和旧式 `os.path.join` 不同，拼完仍是路径对象，能继续调用方法。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `Path("logs") / "app.1.log"` | 跨平台拼路径，类似 Java `Path.resolve` | `/` 调用 `__truediv__`；右边是绝对路径时可能丢弃前缀 |
| `p.parent`、`p.name`、`p.stem` | 拆父目录、文件名、去掉末段后缀的名字 | 分别为 `d`、`"app.1.log"`、`"app.1"` |
| `p.suffix`、`p.suffixes` | 按最后一段或全部后缀分类 | `".log"`、`[".1", ".log"]`；`Path("readme").suffix` 为 `""` |
| `p.exists()`、`p.is_file()`、`p.is_dir()` | 判断存在、普通文件、目录 | 默认跟随符号链接；断链的 `exists()` 为假，`is_symlink()` 仍为真 |
| `d.iterdir()` | 列顶层所有条目 | 含目录，不能把条目数当文件数 |
| `d.glob("*.log")` | 通配匹配顶层日志 | 名为 `old.log` 的目录也匹配；`"**/*.log"` 才递归找日志 |
| `d.rglob("*.log")` | 递归扫描各层日志 | 包含顶层及 `old/app.1.log`；三种遍历都返回迭代器，不保证顺序 |
| `sorted(files, key=lambda p: p.name)` | 按文件名稳定输出 | 会收集为列表；只做求和时不用排序 |
| `p.stat().st_size`、`p.stat().st_mtime` | 查字节数、最后修改时间戳（秒） | 两者都要时存一次 `info = p.stat()`；无需读内容 |
| `sum(p.stat().st_size for p in d.rglob("*") if p.is_file())` | 递归汇总文件大小 | 生成器边扫边加，空目录得 `0`；不计目录项自身大小 |
| `groups.setdefault(p.suffix, []).append(p.name)` | 按扩展名分组 | 键不存在才存入空列表；也可用 `defaultdict(list)` |
| `p.read_text(encoding="utf-8")`、`p.write_text(text, encoding="utf-8")` | 整体读写小文本 | 写入会覆盖；大日志用 `with p.open(encoding="utf-8") as f:` 逐行读 |

## 速查：建目录、改名与搬运

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `d.mkdir(parents=True, exist_ok=True)` | 幂等建目录，等同 `mkdir -p` | 前者补齐缺失父目录，后者允许目录已存在；同名文件仍报 `FileExistsError`。返回 `None` |
| `p.with_name("new.log")`、`p.with_suffix(".txt")` | 只计算新路径 | 分别得到同目录的 `new.log`、`app.1.txt`，磁盘不变 |
| `p.rename(target)` | 同文件系统原子改名，返回新 `Path` | 跨设备可能报 `OSError`；目标文件已存在时 Unix 可能覆盖，Windows 报错 |
| `shutil.move(src, dst)` | 移动文件或目录，可跨设备 | `dst` 是已有目录才移入；不存在则把它当新名字。跨设备复制后删除，非原子 |
| `shutil.copy2(src, dst)` | 复制单文件，尽量保留元数据 | 类似 `cp -p`，保留修改时间，不保证保留所有者 |
| `shutil.copytree(src, dst)` | 递归复制目录树 | 默认目标不能已存在；`dirs_exist_ok=True` 合并时可覆盖同名文件 |
| `shutil.rmtree(d)` | 递归删除整棵目录树 | 不是移入回收站；先核对根目录与清单 |
| `shutil.make_archive(str(base), "zip", root_dir=d)` | 把目录内容打包压缩 | `base` 不带扩展名，放在 `d` 外；返回压缩包路径，不删除源文件 |

## 经典写法：先预览，再给日志加日期前缀

Java 的 `resolveSibling` 在这里对应 `with_name`。先把源、目标配对，既能预览，也避免边遍历边改名。示例均只写自动清理的临时目录。

```python
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as tmp:
    d = Path(tmp)
    (d / "app.log").write_text("ok", encoding="utf-8")
    (d / "old.log").mkdir()
    prefix = "20260812_"
    plan = [(p, p.with_name(prefix + p.name)) for p in sorted(d.glob("*.log"))
            if p.is_file() and not p.name.startswith(prefix)]
    print([(p.name, q.name) for p, q in plan])  # [('app.log', '20260812_app.log')]
    for p, q in plan:
        print(p.rename(q).name)  # 20260812_app.log
```

> **Python 思路**：`Path` 是不可变的路径值。`rename` 返回新路径，旧变量仍指向旧名字。上例目标确定为空；批量重跑要跳过已有前缀，遇到重名不能指望 `rename` 自动保护旧文件。

## 例题：归档达到阈值的文件，保留同名旧档

输入：源目录有 `a.log` 4 B、`b.log` 5 B、`readme` 1 B，另有 `old/c.log` 6 B。归档目录已有 `b.log` 3 B。只搬顶层、不跟随符号链接，所有类型均按 **≥ 4 B** 筛选；同名跳过并记录。预期扫描 3 个，搬走 1 个，冲突 `b.log`；源目录剩 `b.log`、`readme`，归档共 7 B。

先用字典推导记录搬运前的大小；即使没有候选也先建目标目录。每次移动成功才计数，最后重新扫描源目录，避免把搬走的文件算进剩余分组。

```python
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

def files(d):
    return (p for p in d.iterdir() if not p.is_symlink() and p.is_file())

def archive(src, dst, threshold):
    sizes = {p.name: p.stat().st_size for p in files(src)}
    dst.mkdir(parents=True, exist_ok=True)
    moved, conflicts = 0, []
    for name, size in sorted(sizes.items()):
        if size < threshold:
            continue
        target = dst / name
        if target.exists() or target.is_symlink():
            conflicts.append(name)
            continue
        shutil.move(src / name, dst)
        moved += 1

    groups = {}
    for p in sorted(files(src), key=lambda p: p.name):
        groups.setdefault(p.suffix, []).append(p.name)
    total = sum(p.stat().st_size for p in dst.rglob("*")
                if not p.is_symlink() and p.is_file())
    return {"scanned": len(sizes), "archived": moved,
            "remaining_by_ext": groups, "freed_bytes": total}, conflicts

with TemporaryDirectory() as tmp:
    src, dst = Path(tmp) / "logs", Path(tmp) / "archive"
    (src / "old").mkdir(parents=True)
    dst.mkdir()
    (dst / "b.log").write_bytes(b"old")
    for name, n in {"a.log": 4, "b.log": 5, "readme": 1, "old/c.log": 6}.items():
        (src / name).write_bytes(b"x" * n)
    report, conflicts = archive(src, dst, 4)
    print(report)
    print(conflicts, (dst / "b.log").read_bytes())  # ['b.log'] b'old'
    assert report["remaining_by_ext"] == {".log": ["b.log"], "": ["readme"]}
```

原作业的 `freed_bytes` 指**归档目录总字节数**，这里是旧档 3 加新档 4，不是本次搬走的 4。同盘移动也不会释放该盘空间。示例假定单进程独占目录；检查重名和移动不是一个原子操作，并发任务需互斥或使用独立批次目录。

## 自测

**选做 Lab**：在同一个 `with` 内新增 `c.json`（4 B）后再运行一次，随后不改文件再跑一次。两轮 `scanned` 应为 `3、2`，`archived` 为 `1、0`，`freed_bytes` 均为 `11`，冲突始终只有 `b.log`，旧档内容不变。

[原作业](./ch23_assignment.py) 均为选练，推荐 `group_by_extension`、`add_date_prefix`、`archive_large_logs`。 [展开原讲义](./full.md) · [复习卡](./review.md)
