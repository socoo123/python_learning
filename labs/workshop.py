"""从项目起点创建个人工作区；用同一组黑盒用例验收个人版或参考版。"""

import argparse
from pathlib import Path

import pytest

ROOT = Path(__file__).parent
PROJECTS = ROOT / "projects"
WORK = ROOT / "work"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "check", "reference"))
    parser.add_argument("project", choices=sorted(p.parent.name for p in PROJECTS.glob("*/brief.md")))
    args = parser.parse_args()
    project = PROJECTS / args.project
    destination = WORK / f"{args.project}.py"
    if args.action == "start":
        WORK.mkdir(exist_ok=True)
        source = (project / "starter.py").read_text(encoding="utf-8")
        try:
            with destination.open("x", encoding="utf-8") as out:
                out.write(source)
        except FileExistsError:
            print("已保留现有实现，未覆盖：", destination)
        else:
            print("练习文件：", destination)
        print(f"验收：uv run python -m labs.workshop check {args.project}")
        return 0

    options = [str(project / "test_acceptance.py"), "-v", "--tb=short"]
    if args.action == "check":
        if not destination.is_file():
            parser.error(f"尚未开始。先运行 uv run python -m labs.workshop start {args.project}")
        options.append("--lab-work")
    print("验收对象：", destination if args.action == "check" else project / "reference.py")
    return pytest.main(options)


if __name__ == "__main__":
    raise SystemExit(main())
