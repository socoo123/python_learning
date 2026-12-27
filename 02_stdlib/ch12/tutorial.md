# Ch12 · 现代工具链：logging 结构化日志、配置分层与项目结构

订单服务上线后，运维想只看支付慢请求，还要临时打开数据库调试日志。靠 `print` 得逐处改代码；用标准库 `logging`，业务模块只记录事件，应用入口统一决定哪些事件送到哪里。端口、日志级别和密钥由部署环境注入，不必为每个环境重新打包。

## 一条日志会输出几次？

![源 Logger 放行两条订单日志后，DEBUG 只写文件，WARNING 同时写文件和控制台。](../../web/assets/diagrams/ch12.svg)

`DEBUG(10) < INFO(20) < WARNING(30) < ERROR(40) < CRITICAL(50)`。事件级别必须**不低于**源 Logger 和目标 Handler 各自的门槛。要让文件收 DEBUG、控制台只收 INFO，源 Logger 必须放行 DEBUG；已丢弃的记录，文件端救不回来。

## 速查：记录、路由与格式

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `logging.getLogger(__name__)` | 按模块获取记录器，同名返回同一对象 | `order.db` 是 `order` 的子节点；无参或 `logging.info()` 用的是 root |
| `logger.setLevel(logging.INFO)` | 设置本模块最低级别 | 也接受 `"INFO"`；非根 Logger 默认 `NOTSET`，向上找有效级别，root 初始为 WARNING |
| `logging.getLevelNamesMapping()` | Python 3.11+ 公开的级别名查表接口 | `mapping["debug".strip().upper()]` → `10`；`INFO` → `20`，`WARN` → `30` |
| `logger.info("order_id=%s", oid)` | 按固定严重度记录，延迟字符串插值 | 用 `%s` 而非 SLF4J 的 `{}`；还有 `debug`、`warning`、`error`、`critical` |
| `logger.log(level, msg)` | 严重度由事件参数决定 | `level` 传整数；别把部署时的过滤门槛当成事件严重度 |
| `logger.isEnabledFor(logging.DEBUG)` | 跳过昂贵的诊断数据构造 | 延迟插值不能阻止实参中的函数先执行 |
| `logging.StreamHandler()` | 对应 ConsoleAppender | 默认写 stderr；传 `io.StringIO()` 可在内存验收 |
| `logging.FileHandler(path, encoding="utf-8")` | 写入文件，默认追加 | 它也是 StreamHandler 的子类，查重时别误当控制台 |
| `handler.setLevel(logging.WARNING)` | 按输出目标再次过滤 | 默认 `NOTSET`，不额外过滤 |
| `handler.setFormatter(logging.Formatter(fmt))` | 对应 PatternLayout | `%(asctime)s [%(levelname)s] %(name)s: %(message)s` 依次是时间、级别、来源、消息 |
| `logger.addHandler(handler)` | 挂载输出目标 | 每次新建再挂就会重复输出；先查本地 `logger.handlers`，按目标查重 |
| `logger.propagate = False` | 本节点独立输出时停止向上转发 | 默认还会交给祖先的 Handler，不再检查祖先 Logger 的级别；通常只在 root 挂一次 |
| `logging.config.dictConfig(cfg)` | 应用入口加载类似 logback.xml 的配置 | 先 `import logging.config`；版本必须为 1，引用不存在的格式器会报 `ValueError` |

## 速查：配置分层与 uv 工程

12-Factor 的要点是把部署配置移出代码。本章约定：**只接收 `.env` 声明的键，同名环境变量覆盖文件值，缺项再用代码默认值**。键白名单是本章的选择，不是 Python 自动行为。`.env` 列入 `.gitignore`，密钥不进日志。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `os.environ.get("APP_PORT", "8000")` | 读取可选配置 | 缺键才用默认值；显式 `""` 仍是空串，不能用 `or` 替代 |
| `os.environ["DB_DSN"]` | 强制要求部署提供配置 | 缺键抛 `KeyError`；非空、类型仍需另验 |
| `Path(path).read_text(encoding="utf-8").splitlines()` | 按行读取本地 `.env` | 来自 `pathlib`；生产需要变量展开等语法时可用第三方 `python-dotenv` |
| `line.split("=", 1)` | 只切第一个等号 | `TAG=a=b` → `['TAG', 'a=b']`；端口也先保留为字符串 |
| `os.environ if environ is None else environ` | 允许注入配置源，避免依赖机器状态 | 显式传 `{}` 就不读真实环境 |
| `[project]` | 在 `pyproject.toml` 声明项目，类似 Maven 的 POM | `requires-python` 约束解释器，`dependencies` 放基础依赖，工具配置另放 `[tool.pytest.ini_options]` |
| `uv venv` | 创建项目虚拟环境 `.venv` | 环境不入库；`pyproject.toml` 和锁定具体版本的 `uv.lock` 都入库 |
| `uv add fastapi` | 添加项目依赖并更新锁文件 | 不只是往当前环境装包 |
| `uv sync --extra web` | 按锁文件同步环境并启用可选依赖 | `web` 在 `[project.optional-dependencies]` 声明 |
| `uv run pytest` | 用项目环境运行测试 | 正式项目常用 `src/order_app/` 放包、`tests/` 放测试；`__init__.py` 标记普通包，包内可 `from .db import conn` |

## 经典写法：用配置字典接线，按字段记录事件

Python 不需要另装日志门面和实现。入口一次性配置 root，业务用具名 Logger；`root` 按名引用 Handler，Handler 再引用 Formatter。这里用内存流代替控制台，便于核对采集到的原文。

```python
import io, logging.config

out = io.StringIO()
logging.config.dictConfig({
    "version": 1, "disable_existing_loggers": False,
    "formatters": {"standard": {"format": "%(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "stream": out,
                             "formatter": "standard", "level": "INFO"}},
    "root": {"level": "DEBUG", "handlers": ["console"]},
})
logger = logging.getLogger("order.api")

def emit(level, event, **fields):
    parts = [f"event={event}"]
    parts.extend(f"{k}={v}" for k, v in fields.items())
    logger.log(level, " ".join(parts))

emit(logging.WARNING, "payment_slow", order_id=123, elapsed_ms=2300)
print(out.getvalue().rstrip())  # WARNING order.api event=payment_slow order_id=123 elapsed_ms=2300
```

`**fields` 保持传入顺序，没字段时也没有尾空格。采集端按 `key=value` 解析后能按 `elapsed_ms` 聚合；这里限定字段值不含空白。自由文本含换行或空格时，改用 `json.dumps` 编码整条事件。双写时在 `handlers` 增加带 `filename` 的 `logging.FileHandler`，并把它的名字加入 `root["handlers"]`。

## 经典写法：把本地配置先解析成字典

不用把文件内容写进全局环境。以下用字符串代替文件读取，只识别整行注释，不处理行内注释或转义。

```python
text = '# local\nexport APP_PORT = "8000"\nTAG=blue=v2\nFLAG\nNOTE=\n'
config = {}
for raw in text.splitlines():
    line = raw.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.removeprefix("export ").split("=", 1)
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    config[key.strip()] = value
print(config)  # {'APP_PORT': '8000', 'TAG': 'blue=v2', 'NOTE': ''}
```

## 例题：两次初始化，启动日志只出现一次

**输入**：文件已解析为 `LOG_LEVEL=debug`、`APP_PORT=8000`。第一次部署覆盖级别为 `warning`；第二次只覆盖端口为 `9000`，还传入无关的 `PATH`。复用同一记录器，启动事件固定为 INFO。

**要求**：第一次级别为 30、无输出；第二次恢复到 10，只新增一行 `event=app_started port=9000`。未知级别应在启动时报错。先按文件键合并，再校验级别，最后给独立记录器挂一次目标流。

```python
import io, logging

base = {"LOG_LEVEL": "debug", "APP_PORT": "8000"}
out = io.StringIO()
logger = logging.getLogger("order")
logger.propagate = False

def start(env):
    cfg = {k: env.get(k, v) for k, v in base.items()}
    name = cfg.get("LOG_LEVEL", "INFO").strip().upper()
    levels = logging.getLevelNamesMapping()
    if name not in levels:
        raise ValueError(f"未知日志级别 {name!r}，可选：{', '.join(levels)}")
    logger.setLevel(levels[name])
    if not any(getattr(h, "stream", None) is out for h in logger.handlers):
        logger.addHandler(logging.StreamHandler(out))
    logger.info("event=app_started port=%s", cfg.get("APP_PORT", "8000"))
    print(logger.level, out.getvalue().splitlines())

start({"LOG_LEVEL": "warning"})                # 30 []
start({"APP_PORT": "9000", "PATH": "x"})    # 10 ['event=app_started port=9000']
```

> **Python 思路**：每次从原始默认值推导新字典，不修改 `base`。否则第一次的 `warning` 会残留到第二次，即使 Handler 完全正确，启动日志也会消失。

## 自测

**选做**：改例题，让空端口表示禁用监听。将第二次输入换成 `{"APP_PORT": ""}`，要求输出 `10 ['event=listener_disabled']`，不能回退到 `8000`，也不能再记录启动端口。

原题选练：`log_event`（§12.5）、`load_config`（§12.8）、`bootstrap`（§12.10）。[原作业](./ch12_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
