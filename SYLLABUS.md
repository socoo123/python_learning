# Python 工程手册 · 章节地图

每章第一列是精简教材，最后一列是原版讲义。**先读你需要的那一行**；不要把整份目录当作前置条件。[全站函数速查](web/modules/reference.html)可用中文用途或 API 名称检索。

## 01 · Python 语言核心

| 精简教材 | 查什么 | 详细讲义 |
|---|---|---|
| [Ch01 从 Java 到 Python](01_python_core/ch01/tutorial.md) | uv、类型、真假值、解包、格式化、测试、模块入口 | [原文](01_python_core/ch01/full.md) |
| [Ch02 内置容器](01_python_core/ch02/tutorial.md) | list、tuple、dict、set、排序、聚合、可变默认值 | [原文](01_python_core/ch02/full.md) |
| [Ch03 控制流与迭代](01_python_core/ch03/tutorial.md) | 推导式、for-else、enumerate、zip、迭代器、yield | [原文](01_python_core/ch03/full.md) |
| [Ch04 函数和装饰器](01_python_core/ch04/tutorial.md) | 函数参数、闭包、装饰器展开、重试、缓存 | [原文](01_python_core/ch04/full.md) |
| [Ch05 对象与协议](01_python_core/ch05/tutorial.md) | dataclass、property、继承、魔术方法、对象相等性 | [原文](01_python_core/ch05/full.md) |
| [Ch06 异常与资源](01_python_core/ch06/tutorial.md) | 异常链、文件 IO、with、contextmanager、事务 | [原文](01_python_core/ch06/full.md) |
| [Ch07 类型和接口](01_python_core/ch07/tutorial.md) | 联合类型、Callable、Protocol、泛型、TypedDict、mypy | [原文](01_python_core/ch07/full.md) |

## 02 · 标准库与数据处理

| 精简教材 | 查什么 | 详细讲义 |
|---|---|---|
| [Ch08 collections](02_stdlib/ch08/tutorial.md) | 频率、分组、去重、滚动窗口、具名元组 | [原文](02_stdlib/ch08/full.md) |
| [Ch09 itertools 与 functools](02_stdlib/ch09/tutorial.md) | 惰性组合、相邻分组、累积、缓存与偏函数 | [原文](02_stdlib/ch09/full.md) |
| [Ch10 正则与字符串](02_stdlib/ch10/tutorial.md) | 匹配、提取、分组、替换、脱敏、报表格式 | [原文](02_stdlib/ch10/full.md) |
| [Ch11 JSON、CSV 和时间](02_stdlib/ch11/tutorial.md) | 序列化、导出、日期推算、时区与对账日 | [原文](02_stdlib/ch11/full.md) |
| [Ch12 日志、配置与项目组织](02_stdlib/ch12/tutorial.md) | 日志级别、格式、输出目标、环境变量和配置优先级 | [原文](02_stdlib/ch12/full.md) |

## 03 · Web 工程

| 精简教材 | 查什么 | 详细讲义 |
|---|---|---|
| [Ch13 HTTPX](03_web_framework/ch13/tutorial.md) | 参数、请求体、连接池、超时、状态码、重试与测试替身 | [原文](03_web_framework/ch13/full.md) |
| [Ch14 FastAPI 与 Pydantic](03_web_framework/ch14/tutorial.md) | 请求模型、CRUD、响应过滤、错误和文档 | [原文](03_web_framework/ch14/full.md) |
| [Ch15 路由与参数](03_web_framework/ch15/tutorial.md) | Path、Query、分页排序、嵌套、文件、路由顺序 | [原文](03_web_framework/ch15/full.md) |
| [Ch16 依赖注入](03_web_framework/ch16/tutorial.md) | Depends、资源回收、共享依赖和鉴权 | [原文](03_web_framework/ch16/full.md) |
| [Ch17 中间件与异常](03_web_framework/ch17/tutorial.md) | 请求顺序、短路、全局异常处理、CORS | [原文](03_web_framework/ch17/full.md) |
| [Ch18 异步并发](03_web_framework/ch18/tutorial.md) | async/await、任务、并发等待、取消和阻塞风险 | [原文](03_web_framework/ch18/full.md) |
| [Ch19 SQLAlchemy](03_web_framework/ch19/tutorial.md) | 映射、查询、会话、事务、关系加载和迁移 | [原文](03_web_framework/ch19/full.md) |
| [Ch20 API 测试](03_web_framework/ch20/tutorial.md) | TestClient、fixture、依赖替换、参数化、隔离和覆盖率 | [原文](03_web_framework/ch20/full.md) |
| [Ch21 认证与授权](03_web_framework/ch21/tutorial.md) | 密码存储、登录、JWT、角色和资源归属 | [原文](03_web_framework/ch21/full.md) |
| [Ch22 服务部署](03_web_framework/ch22/tutorial.md) | ASGI、worker、配置、容器、健康探针与选型 | [原文](03_web_framework/ch22/full.md) |

延伸：[物流回调实战](labs/projects/shipping/brief.md)与[考试批改实战](labs/projects/exam/brief.md)。[原考试系统蓝图](03_web_framework/lab/README.md)保留完整需求；实战只选有并发风险的一段。

## 04 · 运维与自动化

| 精简教材 | 查什么 | 详细讲义 |
|---|---|---|
| [Ch23 文件管理](04_devops_scripts/ch23/tutorial.md) | pathlib、遍历、批量改名、归档与冲突处理 | [原文](04_devops_scripts/ch23/full.md) |
| [Ch24 进程管理](04_devops_scripts/ch24/tutorial.md) | subprocess、超时、返回码、psutil、监控阈值 | [原文](04_devops_scripts/ch24/full.md) |
| [Ch25 命令行工具](04_devops_scripts/ch25/tutorial.md) | Typer、子命令、Rich、退出码和 CLI 测试 | [原文](04_devops_scripts/ch25/full.md) |
| [Ch26 日志与定时任务](04_devops_scripts/ch26/tutorial.md) | 流式提取、按分钟聚合、阈值、schedule | [原文](04_devops_scripts/ch26/full.md) |
| [Ch27 巡检与告警](04_devops_scripts/ch27/tutorial.md) | 资源、端口、检查结果汇总、Webhook 与告警策略 | [原文](04_devops_scripts/ch27/full.md) |

## 05 · AI 应用与 Agent

| 精简教材 | 查什么 | 详细讲义 |
|---|---|---|
| [Ch28 调用模型](05_ai_framework/ch28/tutorial.md) | OpenAI、Anthropic、消息、用量成本、重试与历史 | [原文](05_ai_framework/ch28/full.md) |
| [Ch29 Prompt 与结构化输出](05_ai_framework/ch29/tutorial.md) | 模板、示例、JSON、Schema、语义校验 | [原文](05_ai_framework/ch29/full.md) |
| [Ch30 LangChain](05_ai_framework/ch30/tutorial.md) | Runnable、LCEL、批量、流式、记忆隔离、SDK 选型 | [原文](05_ai_framework/ch30/full.md) |
| [Ch31 RAG](05_ai_framework/ch31/tutorial.md) | 切片、向量、相似度、召回、上下文、来源和拒答 | [原文](05_ai_framework/ch31/full.md) |
| [Ch32 工具调用与 Agent](05_ai_framework/ch32/tutorial.md) | 工具注册、动作校验、观察、权限、终止条件 | [原文](05_ai_framework/ch32/full.md) |
| [Ch33 AI 服务](05_ai_framework/ch33/tutorial.md) | 依赖注入、缓存、限流、成本、SSE、队列与背压 | [原文](05_ai_framework/ch33/full.md) |

延伸：[可核验引用的知识库](labs/projects/evidence/brief.md)与[可恢复的审批 Agent](labs/projects/approval/brief.md)。

## 本机选练

精简版例题有答案，原题库按需练，不参与阅读进度。示例：`uv run pytest 01_python_core/ch01 -k parse_sku`。原题有的留空，有的可能已有你的实现。Web 章按需加 `--extra web`，运维章 `--extra devops`，Ch30 离线链使用 `--extra handbook`。只有主动尝试外部模型或向量库时才考虑完整 `--extra ai`。请使用合成数据，不把凭证和客户原文放进教材或对话。
