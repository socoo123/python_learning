# Ch22 · FastAPI 部署：ASGI、Uvicorn、Gunicorn、Docker 与框架选型

订单服务平时最多用 48 条数据库连接，为什么滚动发布时会撞上 56 条的上限？从 Java 服务迁来，容易把一个容器当成一个 JVM，漏算了每个 Python 工作进程各自持有的连接池。

部署时先分清谁接请求、谁管进程、谁决定实例能否接流量。FastAPI 是应用，Uvicorn 监听端口并按 ASGI 协议调用它；进程数和副本数则由部署方案决定。

![Uvicorn 通过 ASGI 调用 FastAPI；每个进程各有一个连接池，单个 Pod 的两个池合计最多用 16 条连接。](../../web/assets/diagrams/ch22.svg)

## 速查：ASGI 与进程

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `await app(scope, receive, send)` | 理解 ASGI 调用约定 | `scope` 描述连接，另两个异步函数收发事件；除 HTTP 外还支持 WebSocket 和应用生命周期 |
| `uvicorn main:app --reload` | 本地开发热重载 | 导入 `main.py` 的 `app` 对象；生产去掉 `--reload`，不能与 `--workers` 同用 |
| `uvicorn main:app --workers 2` | 直接管理多个工作进程 | 父进程监控子进程；单进程 Uvicorn 也能上生产，Kubernetes 常用每容器一个进程、多 Pod 扩容 |
| `gunicorn main:app -w 2 -k uvicorn_worker.UvicornWorker -b 0.0.0.0:8000` | 在 Unix 上用 Gunicorn 管理、补拉进程 | 另装 `gunicorn` 和 `uvicorn-worker`。原题里的 `uvicorn.workers.UvicornWorker` 是已弃用的旧路径 |
| `max(1, 2 * cores + 1)` | 读懂旧容量经验式 | 原题 4 核算 9，不能当 ASGI 配额。按容器 CPU、内存、连接预算筛选，再压测吞吐和 p99 |
| `subprocess.run(argv, check=True)` | 发布脚本安全传参 | `argv = ["uvicorn", "main:app", "--workers", str(n)]`；一项一个参数，不拼 shell 字符串 |

在启用 GIL 的常规 CPython 中，同一解释器的多个线程不能并行执行纯 Python 字节码。`await` 能在等待 I/O 时服务其他请求，却不能让 CPU 密集循环让出事件循环。后者可拆到多进程或独立任务服务，别把增加线程数当成利用多核的保证。

## 速查：配置与发布检查

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `class Settings(BaseSettings):` | 像 `@ConfigurationProperties` 一样绑定并校验配置 | 无默认值的字段必填；`redis_url: str \| None = None` 才允许省略。构造失败抛 `ValidationError` |
| `SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")` | 从本地文件加载并容忍无关字段 | 赋给 `model_config`；通常构造参数优先于环境变量，再到 `.env`、字段默认值。忽略多余项也可能藏住拼写错误 |
| `@lru_cache`、`Depends(get_settings)` | 在进程内复用配置并注入端点 | 无参工厂返回 `Settings()`；测试改环境后用 `get_settings.cache_clear()`，线上更新需让各进程重载配置 |
| `FastAPI(lifespan=lifespan)` | 在接流量前发现错误 | 在 `@asynccontextmanager` 的 `yield` 前调用 `get_settings()` 并建池，退出时关池。只写 `Depends` 会推迟到请求时才校验 |
| `settings.model_dump(include={"app_name", "debug"})` | 启动日志只放允许公开的字段 | 密钥用 `SecretStr`，日志也排除数据库和 Redis URL。原题练习空值标未设、短值全遮、长值露前缀；生产不必露前缀 |

类型正确不等于允许发布。原题用四个独立的 `if` 按序收集问题：生产开调试、沿用开发密钥、密钥不足 16 字符、生产多副本写本地 SQLite。一次列全，列表非空就拦截。16 字符只是题设，真实密钥须按算法要求随机生成并由密钥管理系统注入。

## 速查：Docker 分层与探针

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `FROM python:3.14-slim AS builder` | 隔离构建工具，便于使用 manylinux wheel | 构建和运行阶段用相同 Python、系统与架构；发布时固定基础镜像及 uv 版本 |
| `COPY pyproject.toml uv.lock ./` | 让依赖层命中缓存 | 在 `/app` 先复制清单，运行 `uv sync --locked --no-dev --extra web --no-install-project`，再复制业务源码 |
| `COPY --from=builder /app/.venv /app/.venv` | 运行镜像只带虚拟环境、必要系统库和源码 | 保持虚拟环境绝对路径；创建普通用户后 `USER appuser`，不要把 `.env` 打入镜像 |
| `CMD ["/app/.venv/bin/uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]` | 让服务器直接接收容器终止信号 | 用 exec 形式；容器内只绑回环地址，外部端口映射就访问不到 |
| `docker run -d -p 127.0.0.1:8080:8000 -e DEBUG=false orders:1` | 宿主机 8080 转到容器 8000，运行时注入配置 | 脚本按 `sorted(env or {})` 追加 `-e`、`KEY=VALUE`，镜像名最后。不要把密钥放进命令行 |
| `HEALTHCHECK`、`@app.get("/health")` | Docker 定期检查 HTTP 状态 | 失败达阈值标为 `unhealthy`，不自动重启。原题返回状态、应用名、环境、版本、调试开关；对外只给必要信息 |
| `startupProbe`、`livenessProbe` | 给慢启动留时间，识别进程卡死 | 前者成功后才启用存活和就绪探针；启动或存活持续失败会触发容器重启策略。存活检查不依赖共享数据库 |
| `readinessProbe` | 判断是否能接业务流量 | 必要资源未就绪或正在排空时返回 503；失败后从常规 Service 流量中摘除，不因此重启 |

## 经典写法：把字符串环境变量变成类型化配置

`bool("false")` 在 Python 中是 `True`，因为字符串非空。下面用临时环境演示真实解析，退出后恢复原值。示例依赖 `--extra web`。

```python
from functools import lru_cache
from unittest.mock import patch
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ORDER_")
    debug: bool
    pool_size: int = Field(gt=0)

@lru_cache
def get_settings() -> Settings:
    return Settings()

with patch.dict("os.environ", ORDER_DEBUG="false", ORDER_POOL_SIZE="8"):
    cfg = get_settings()
    print(cfg.model_dump(include={"debug", "pool_size"}))  # {'debug': False, 'pool_size': 8}
get_settings.cache_clear()
```

> **Python 思路**：把无参工厂本身交给 `Depends(get_settings)`，不要写成 `Depends(get_settings())`。缓存复用的是当前进程里的返回值，不是跨副本的 Spring 单例。

## 例题：滚动发布会不会耗尽数据库连接？

订单服务有 3 个 Pod，每个 2 个 worker，每个 worker 一个连接池，常规上限 6，允许额外借 2 条。数据库为本服务留出 56 条。分别核对稳态和新旧实例重叠、同时持池的 Pod 增至 4 个时的连接上界，要求超额就拒绝发布。预期为 `48 通过` 和 `64 超额 8`。

先求每个池的硬上限，再乘实际可能同时持池的进程数。不能只乘副本数，也不能漏掉 `max_overflow`。

```python
def check_budget(pods, workers, pool_size, max_overflow, budget):
    peak = pods * workers * (pool_size + max_overflow)
    excess = peak - budget
    return peak, f"超额 {excess}" if excess > 0 else "通过"

for pods in (3, 4):
    print(*check_budget(pods, workers=2, pool_size=6, max_overflow=2, budget=56))
```

这是有界池的最坏情况，不是启动即占用量。估算重叠数还要算上尚未关池的终止中实例。若将每池额外额度降为 1，发布峰值正好是 56；还要压测获取连接的等待时间，确认没有把数据库故障换成请求超时。

## 速查：按交付物选择框架

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `FastAPI()` | 类型驱动的异步 API | Pydantic 校验、OpenAPI 和 `/docs` 开箱即用；ORM、管理后台另选 |
| `Flask(__name__)` | 维护轻量 WSGI 服务或少量路由 | 可写异步视图，但传统 WSGI 下每个请求仍占一个 worker；校验、文档和 ORM 按需组合 |
| `django.contrib.admin` | 快速交付带权限的运营后台 | Django 内置 ORM、认证、Admin，支持 ASGI；REST 文档通常另配，异步调用链要核查同步中间件 |

## 自测

**选做**：修改例题，使它接受每批实例的 `(Pod 数, 每 Pod 的 worker 数)`。旧版 `(3, 2)`、新版 `(1, 1)` 同时在线，其他参数不变，应输出 `56 通过`；新版增加到 `(2, 1)` 时应输出 `64 超额 8`。

[原作业](./ch22_assignment.py)（均为选练，推荐 `get_settings`、`build_docker_run_command`、`check_production_readiness`） · [展开原讲义](./full.md) · [复习卡](./review.md)
