from importlib import import_module
from types import ModuleType

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--lab-work", action="store_true", help="验收 labs/work 下的个人实现")


@pytest.fixture(scope="module")
def target(request: pytest.FixtureRequest) -> ModuleType:
    project = request.path.parent.name
    if request.config.getoption("--lab-work"):
        return import_module(f"labs.work.{project}")
    return import_module(f"labs.projects.{project}.reference")
