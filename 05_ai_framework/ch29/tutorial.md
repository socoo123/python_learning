# Ch29 · Prompt 工程与结构化输出

用户只说「屏幕清晰」，模型却把「续航长」也列成优点。这样的 JSON 能入库吗？批量分析评论时，用 Prompt 模板示范怎么答，用结构化输出约束字段，再回到原文核对内容。

![评论只写了「屏幕清晰」，即使 JSON 和字段都合法，核对原文时也要拒收「续航长」。](../../web/assets/diagrams/ch29.svg)

## 速查：模板与少样本提示

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `"评论:{review}".format(review="好用")` | 按名字填占位符 | 得到 `评论:好用`；模板中要原样输出花括号写 `{{`、`}}` |
| `template.format_map(fields)` | 直接用映射填模板 | 查的是 `fields[key]`；普通字典缺键抛 `KeyError` |
| `def __missing__(self, key):` | 在 `dict` 子类里定义缺键行为 | 可选类目缺失时返回空串；`get()` 不触发此钩子 |
| `def prompt(review, **meta):` | 分开必填正文和可选元数据 | `prompt("好用", category="键盘")` 中 `meta` 是字典 |
| `json.dumps(text, ensure_ascii=False)` | 把输入编码成带引号的 JSON 字符串 | 保留中文，转义换行和引号；不能单靠转义防提示注入 |
| `f"输入:{x}\n输出:{y}"` | 示范一组输入与目标输出 | 待答项用 `y=""`，写「待定」可能被照抄 |
| `"\n\n".join(parts)` | 用空行分隔指令、示例和问题 | 顺序由 `parts` 决定，末尾不追加分隔符 |

## 经典写法：用一个函数生成评论分析请求

**zero-shot** 只给指令和新输入。**few-shot（少样本）** 再给几个输入输出对，让模型按样续写。这里一正一负示范「摘原文，没提到就写空列表」。先试 1～3 个例子，每条都消耗 token。

```python
import json

class Options(dict):
    def __missing__(self, key):
        if key == "category":
            return ""
        raise KeyError(key)

RULES = ("你是评论分析员。类目:{category}\n只返回一个 JSON 对象。"
         "sentiment 为正面、负面或中性，score 为 1 到 5 的整数。"
         "pros 和 cons 分别列出优缺点的连续原文片段，没有则用 []。")
EXAMPLES = [
    ("物流快", '{"sentiment":"正面","score":5,"pros":["物流快"],"cons":[]}'),
    ("按键失灵", '{"sentiment":"负面","score":1,"pros":[],"cons":["按键失灵"]}'),
]

def pair(text, answer=""):
    return f"输入:{json.dumps(text, ensure_ascii=False)}\n输出:{answer}"

def prompt(review, **meta):
    parts = [RULES.format_map(Options(meta))]
    parts.extend(pair(text, answer) for text, answer in EXAMPLES)
    parts.append(pair(review))
    return "\n\n".join(parts)

print(prompt("屏幕清晰"))
```

> **Python 思路**：不像 Java `String.format` 按位置取值，`format_map` 让映射决定缺键策略。类目可缺，必填的 `review` 漏传则报错。只格式化指令，示例 JSON 无需转义花括号。

## 步骤式提示：只验收能复核的证据

原 §29.7 的思维链（CoT）提示用标签分隔推理和答案。标签便于提取，却不能证明正确。不索要模型内部推理，改让示例展示**可复算的字段**。

「3 件单价 47 元，满 100 减 20」只需返回 `{"subtotal":141,"discount":20,"paid":121}`。服务重算 `3 * 47`、核对满减门槛和实付。评论则核对引文；有出处不代表情感判对了。

## 速查：提取 JSON 与校验输出

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `Review.model_json_schema()` | 导出契约，优先在生成端约束格式 | 按接口支持的子集配置 OpenAI Chat 的 `response_format` 或 Anthropic 工具的 `input_schema` |
| `re.search(pattern, raw, re.S)` | 在带说明的多行文本里定位候选对象 | `re.S` 让点号跨行；没找到返回 `None` |
| `m.group(1)` | 取第一对捕获括号里的正文 | `(?:json)?` 是可选的非捕获组；`m.group(0)` 取整段匹配 |
| `json.loads(text)` | 把 JSON 对象文本解码成字典 | 前后允许空白，不允许解释文字；语法错抛 `json.JSONDecodeError` |
| `Review.model_validate(data)` | 字典转带校验的模型实例 | 相当于 Jackson 绑定加 Bean Validation；成功后读 `result.score` |
| `Review.model_validate_json(raw)` | 直接校验干净的 JSON 文本 | 不用先 `loads`；此入口的 JSON 语法错也报 `ValidationError` |
| `Literal["正面", "负面", "中性"]` | 限制标签取值 | 单写 `str` 也会放过「好评」 |
| `Field(strict=True, ge=1, le=5)` | 校验整数类型和闭区间 | 普通 `int` 能把 `"5"` 转成 `5`；严格模式拒绝字符串，范围约束拒绝 `6` |
| `ConfigDict(extra="forbid")` | 拒绝未声明的字段 | 默认忽略多余键；禁止后可发现输出格式漂移 |
| `exc.errors()[0]["loc"]` | 从 `ValidationError` 定位首个错误 | 缺评分得到 `('score',)`；列表元素出错还带下标 |

## 例题：拒收没有原文依据的优点

**题意**：离线回放「屏幕清晰」的响应。裸 JSON、带说明、带 Markdown 围栏都应输出 `正面 5`。每个优缺点必须是非空原文片段。区分三种拒收原因：6 分、捏造「续航长」、纯说明。

**解法**：优先取围栏内对象，`json` 标记可省，`.*?` 遇到匹配的围栏结尾就停。否则用贪婪的 `.*` 从首个 `{` 取到末个 `}`，保留嵌套对象。正则只找边界。

```python
import json
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationError

class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sentiment: Literal["正面", "负面", "中性"]
    score: int = Field(strict=True, ge=1, le=5)
    pros: list[str]
    cons: list[str]

def decode(raw):
    fence = re.search(r"`{3}(?:json)?\s*(\{.*?\})\s*`{3}", raw, re.S)
    if fence:
        return json.loads(fence.group(1))
    obj = re.search(r"\{.*\}", raw, re.S)
    return json.loads(obj.group(0) if obj else raw)

def accept(text, raw):
    result = Review.model_validate(decode(raw))
    for quotes in (result.pros, result.cons):
        for quote in quotes:
            if not quote.strip() or quote not in text:
                raise ValueError("证据不在原文")
    return result

good = '{"sentiment":"正面","score":5,"pros":["屏幕清晰"],"cons":[]}'
mark = "`" * 3
responses = [good, f"结果:{good}。完", f"{mark}json\n{good}\n{mark}",
             good.replace("5", "6"), good.replace("屏幕清晰", "续航长"), "暂无结果"]
for raw in responses:
    try:
        item = accept("屏幕清晰", raw)
        print(item.sentiment, item.score)
    except json.JSONDecodeError:
        print("JSON 无效")
    except ValidationError as exc:
        print("字段错误", exc.errors()[0]["loc"])
    except ValueError as exc:
        print(exc)
```

后三行是 `字段错误 ('score',)`、`证据不在原文`、`JSON 无效`。两类解析异常都继承 `ValueError`，应先捕获。此兜底仅适合单对象接口；并列裸对象会被一起截取，解码失败。

接入时用 `accept(text, call_llm(prompt(text)))` 收口。回放类似 WireMock，能测管道；比较提示效果则要用同一批人工标注评论。

## 自测

**选做**：让 `accept` 要求正面评论有优点证据。把 `good` 的 `pros` 改成 `[]`，应提示「缺少正面证据」；再改为中性、3 分，应输出 `中性 3`。

原题均为选练，推荐 `build_few_shot_prompt`、`parse_json_lenient`、`analyze_review`。原作业的评分允许类型转换，例题采用更严格的入库规则。

[原作业](./ch29_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
