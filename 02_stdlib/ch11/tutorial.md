# Ch11 · 数据交换：json / csv / datetime 与时区

`2026-07-20T17:00:00Z` 的收款为什么不在 20 日的账里？`Z` 表示 UTC，同一时刻在北京已是 **21 日 01:00**。用标准库 `json` 解消息，`datetime` 换算后再取日期，最后用 `csv` 导出对账表。

## 速查：JSON 报文与文件

| 写法 | 解决什么问题 | 例子或边界 |
| --- | --- | --- |
| `json.loads(s)` | 从字符串解析一个 JSON 值 | 对象、数组、字符串分别变成 `dict`、`list`、`str`；日期仍是字符串 |
| `json.loads(s, parse_float=Decimal)` | 将小数直接读成十进制数 | 默认整数为 `int`、小数为 `float`；`true/false/null` 对应 `True/False/None` |
| `json.dumps(obj)` | 把对象编码成字符串 | `json.dumps([True, None])` → `'[true, null]'` |
| `json.load(f)`、`json.dump(obj, f)` | 读写文件对象，而非字符串 | 文件含一个 JSON 文档用 `load`；JSONL 每行一个值，逐行 `loads` |
| `json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True)` | 回执保留中文、缩进两格、按键排序，方便对比 | 默认 `\u` 转义不丢数据；多行缩进不适合 JSONL |
| `json.dumps(obj, separators=(",", ":"))` | 压缩报文中的分隔空格 | `{"a": 1}` → `{"a":1}` |
| `json.dumps(obj, default=encode)` | 转换嵌套结构中不受支持的值 | `datetime` 默认抛 `TypeError`；钩子须返回可编码的值 |

非法 JSON 抛 `json.JSONDecodeError`（`ValueError` 子类）。让上层记录行号、投递死信队列；返回 `None` 会与合法的 `null` 混淆。

## 速查：日期、时间差与时区

`datetime` 模块的 `date`、`time` 类似 Java 的 `LocalDate`、`LocalTime`。`datetime` 类兼有日期和时间，偏移可选。

| 写法 | 解决什么问题 | 例子或边界 |
| --- | --- | --- |
| `datetime.fromisoformat(s)` | 解析 ISO 日期时间 | Python 3.11+ 直接识别 `Z` 和 `+08:00`；纯日期按零点解析，非法格式抛 `ValueError` |
| `dt.isoformat()` | 输出机器交换用的时间戳 | UTC 输出如 `2026-07-20T17:00:00+00:00` |
| `datetime.strptime(s, "%Y/%m/%d")` | 按指定模板解析非 ISO 文本 | `"2026/07/21"` → 当天零点 |
| `dt.strftime("%Y/%m/%d %H:%M:%S")` | 格式化年月日、时分秒 | `%m` 是月，`%M` 是分，`%H` 是 24 小时制 |
| `date.fromisoformat(s) + timedelta(days=n)` | 推算送达日，自动处理闰年、跨月和跨年 | `2026-12-31` 加一天得 `2027-01-01`；负数往前推 |
| `(end - start).days`、`delta.total_seconds()` | 日期相减得 `timedelta`；取天数或总秒数 | `timedelta(hours=25)` 的 `days` 为 1，总秒数为 90000 |
| `dt.utcoffset()` | 区分无偏移的 naive 与有偏移的 aware | `None` 类似 `LocalDateTime`；`timedelta(0)` 表示零偏移，不是缺失 |
| `dt.replace(tzinfo=timezone.utc)` | 给已确认是 UTC 的 naive 输入补上标记 | 不改变钟面读数，不能拿它换算时区 |
| `dt.astimezone(timezone(timedelta(hours=8))).date()` | 保持同一时刻，换到东八区再取日期 | 类似 Java `withZoneSameInstant`；手动加 8 小时会移动时刻，不会切换时区 |
| `zoneinfo.ZoneInfo("Asia/Shanghai")` | 按地区的历史与夏令时规则换算 | 依赖系统时区库或 `tzdata`；协议明确固定偏移才用 `timezone` |

> **Python 思路**：naive 值调用 `astimezone()` 不会报错，却会按服务器本地时区解释。协议没约定默认时区，就应拒绝缺少偏移的事件。

## 速查：CSV 表格读写

| 写法 | 解决什么问题 | 例子或边界 |
| --- | --- | --- |
| `io.StringIO(text, newline="")`、`buf.getvalue()` | 像 Java 的 `StringReader` / `StringWriter` 一样在内存读写 | 真文件也用 `open(path, "w", encoding="utf-8", newline="")`，避免二次换行 |
| `csv.reader(f)`、`csv.writer(f)` | 按位置读写一行多列 | 能识别引号内的逗号、换行和双引号；默认写出行尾为 `\r\n` |
| `csv.DictReader(f)` | 用首行表头作键，逐行得到字典 | 默认字段是字符串；调价单用 `float(row["price"])` 转数值，财务用 `Decimal` |
| `csv.DictWriter(f, fieldnames=cols)` | 按指定列序导出字典 | `w.writeheader()` 单独写表头，空结果也有列名 |
| `w.writerow(row)`、`w.writerows(rows)` | 写一行或一批，自动处理引号 | `BK,"1,299.00"` 只有两列；`split(",")` 会错拆成三列 |

CSV 读出的 `1,299.00` 仍含逗号，转数值前要按约定处理千分位。表格分析可选第三方 `pandas.read_csv()`；日期格式杂乱可用 `dateutil.parser.parse()`，但要先约定月、日顺序。

## 经典写法：给订单快照注册日期编码器

JSON 没有日期类型。相当于 Jackson 自定义序列化器，这里给 `dumps` 传个函数即可。`datetime` 是 `date` 的子类，一次判断就够。

```python
import json
from datetime import date, datetime, timedelta

def encode(value):
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"不支持序列化：{type(value).__name__}")

paid = datetime.fromisoformat("2026-12-31T10:30:00+08:00")
order = {"买家": "小林", "付款记录": [paid], "送达日": paid.date() + timedelta(days=1)}
print(json.dumps(order, default=encode, ensure_ascii=False))
```

送达日是 `2027-01-01`。遇到 `set` 等未知类型要抛错，否则钩子隐式返回 `None` 会输出 `null`。已有 Pydantic 模型可直接用 `model_dump_json()`。

## 经典写法：按表头重排调价单

把读取器直接交给写入器，不用先建列表。SKU 内的逗号也能原样往返。

```python
import csv
import io

source = io.StringIO('price,sku\r\n549.00,"KB,001"\r\n', newline="")
out = io.StringIO(newline="")
writer = csv.DictWriter(out, fieldnames=["sku", "price"])
writer.writeheader()
writer.writerows(csv.DictReader(source))
print(repr(out.getvalue()))  # 'sku,price\r\n"KB,001",549.00\r\n'
```

## 例题：按北京时间生成每日收款 CSV

**输入**：下方 JSONL，每行一笔收款。**要求**：跳过空行，取北京时间 `2026-07-21` 的记录，按时刻升序，金额两位小数。无匹配也输出表头。

![统一到北京时间再按日筛选。B 在 UTC 仍是 20 日，C 在北京已经到了 22 日。](../../web/assets/diagrams/ch11.svg)

先换算再筛选。B 跨日落在 01:00；A 是 00:30，排在 B 前面；C 恰好是次日零点，被排除。预期输出：

```csv
date,order_id,amount
2026/07/21,A,19.00
2026/07/21,B,75.50
```

```python
import csv
import io
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

events = '''{"order_id":"B","amount":75.5,"occurred_at":"2026-07-20T17:00:00Z"}
{"order_id":"A","amount":19,"occurred_at":"2026-07-21T00:30:00+08:00"}

{"order_id":"C","amount":8,"occurred_at":"2026-07-21T18:00:00+02:00"}'''

def report(text, day):
    target = date.fromisoformat(day)
    beijing = timezone(timedelta(hours=8))
    rows = []
    for line in io.StringIO(text):
        if not line.strip():
            continue
        event = json.loads(line, parse_float=Decimal, parse_int=Decimal)
        dt = datetime.fromisoformat(event["occurred_at"])
        if dt.utcoffset() is None:
            raise ValueError("收款时间缺少时区偏移")
        local = dt.astimezone(beijing)
        if local.date() == target:
            rows.append((local, event["order_id"], event["amount"]))

    rows.sort(key=lambda row: row[0])
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(["date", "order_id", "amount"])
    label = target.strftime("%Y/%m/%d")
    for _, order_id, amount in rows:
        writer.writerow([label, order_id, f"{amount:.2f}"])
    return buf.getvalue()

print(report(events, "2026-07-21"), end="")
```

只缓存当天记录，稳定排序使同时刻的订单保持输入顺序。金额直接解析成 `Decimal`，不经过二进制浮点。

## 自测

**选做 Lab**：把账日改为北京当日 02:00 至次日 02:00，左闭右开，仍按起始日标日期。沿用上例，追加 `{"order_id":"D","amount":2,"occurred_at":"2026-07-21T02:00:00+08:00"}`。查 21 日应依次得到 `D,2.00` 和 `C,8.00`，两行日期均为 `2026/07/21`；A、B 归 20 日。

选练：`parse_price_csv`（§11.6）、`snapshot_to_json`（§11.8）、`daily_reconcile_report`（§11.9）。[原作业](./ch11_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
