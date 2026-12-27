# 复盘：能否解释一段 AI 写的代码？

不按天打卡。选眼前改动涉及的一行，先说出预测，再用[函数速查](web/modules/reference.html)和每章末尾的复习卡核对。原版卡片保留全部问答，按需看。

| 评审时看到 | 先追问 | 对照 |
|---|---|---|
| `if not stock` | 缺失和 0 是同一含义吗？ | [真假值](01_python_core/ch01/review.md) |
| `dict.setdefault` 或 `groupby` | 会改原字典吗？相同的键不相邻怎么办？ | [容器](01_python_core/ch02/review.md) · [迭代工具](02_stdlib/ch09/review.md) |
| 两次遍历同一个 `rows` | 它是列表、生成器还是数据库结果集？ | [迭代](01_python_core/ch03/review.md) |
| `except Exception` 后返回空列表 | 是合法空结果，还是上游不可用？资源谁关？ | [异常和 with](01_python_core/ch06/review.md) |
| `async def` 里调用同步客户端 | 谁阻塞、谁取消？超时是每次还是总预算？ | [HTTP](03_web_framework/ch13/review.md) · [异步](03_web_framework/ch18/review.md) |
| 查到为空再写 | 两个并发请求都判空会怎样？数据库保证什么？ | [事务](03_web_framework/ch19/review.md) · [测试](03_web_framework/ch20/review.md) |
| 一条任务失败就重跑整个批次 | 重试是否覆盖已有文件、重复发通知？ | [文件](04_devops_scripts/ch23/review.md) · [定时](04_devops_scripts/ch26/review.md) |
| 模型返回合法 JSON | 引用真的支持结论吗？它有权操作这笔数据吗？ | [结构化输出](05_ai_framework/ch29/review.md) · [检索](05_ai_framework/ch31/review.md) · [Agent](05_ai_framework/ch32/review.md) |
| 缓存或流式输出 | 跨租户能复用吗？断流后资源和费用是否可控？ | [AI 服务](05_ai_framework/ch33/review.md) |

## 可以直接交给 AI 的评审请求

> 先别改代码。列出这项改动必须保持的业务不变量、最小反例、预期结果和测试证据。特别标明哪些约束由类型、运行时校验、数据库或权限系统提供，哪些只是模型承诺。然后给最小补丁和回退条件；不要修改原有断言来换取通过。

回到[全部章节](SYLLABUS.md)，或者直接挑一个[实战项目](web/modules/labs.html)验收自己的判断。
