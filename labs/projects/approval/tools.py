"""只读告警快照。窗口相对告警时间，不读取本机时钟。"""

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class Incident(StrictModel):
    id: str
    service: str
    at: datetime
    alert: str


class Minute(StrictModel):
    service: str
    end: datetime
    requests: int
    failures: int


class Errors(StrictModel):
    tool: Literal["errors"] = "errors"
    minutes: int
    requests: int
    failures: int


class Release(StrictModel):
    tool: Literal["release"] = "release"
    service: str
    at: datetime
    version: str
    change: str


class Snapshot(StrictModel):
    incidents: tuple[Incident, ...]
    minutes: tuple[Minute, ...]
    releases: tuple[Release, ...]


_data = Snapshot.model_validate_json(Path(__file__).with_name("incidents.json").read_bytes())
INCIDENTS = {incident.id: incident for incident in _data.incidents}


def errors(incident: Incident, minutes: int) -> Errors:
    start = incident.at - timedelta(minutes=minutes)
    requests = failures = 0
    for row in _data.minutes:
        if row.service == incident.service and start < row.end <= incident.at:
            requests += row.requests
            failures += row.failures
    return Errors(minutes=minutes, requests=requests, failures=failures)


def release(incident: Incident) -> Release:
    return max(
        (r for r in _data.releases if r.service == incident.service and r.at <= incident.at),
        key=lambda r: r.at,
    )


Observation = Errors | Release
Decide = Callable[[Incident, tuple[Observation, ...]], str]


class DecisionError(Exception):
    """由策略适配器报告的上游故障。"""


def offline_decide(incident: Incident, observations: tuple[Observation, ...]) -> str:
    counts = next((o for o in observations if isinstance(o, Errors)), None)
    if counts is None:
        return '{"tool":"errors","minutes":5}'
    deployed = next((o for o in observations if isinstance(o, Release)), None)
    if deployed is None:
        return '{"tool":"release"}'
    return json.dumps({
        "tool": "propose_ticket",
        "title": f"{incident.service}：{counts.failures}/{counts.requests} 请求失败，排查 {deployed.version}",
        "priority": "P1" if counts.failures * 10 >= counts.requests else "P2",
    }, ensure_ascii=False)
