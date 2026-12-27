# Ch10 · 正则表达式与字符串处理

同一个 IP 出现在三个地方，要求却不同：白名单里多一个空格就要拒绝，告警正文里要找出所有候选地址，发给客服时又得隐去后两段。先定好是**校验、提取还是替换**，再选 `re` 接口。固定分隔符和首尾清洗留给 `str`，不用把整条处理链塞进一条正则。

## 速查：str 字符串清洗与拼接

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `x in s`、`s.startswith(x)`、`s.endswith(x)` | 查固定子串、前缀、后缀 | `line.startswith('#')` 识别注释行 |
| `s.strip()`、`s.lstrip()`、`s.rstrip()` | 去两端、左端、右端空白 | `strip('ab')` 去两端的字符集合，不是整个前缀 |
| `s.removeprefix(x)`、`s.removesuffix(x)` | 去掉一次完整前缀、后缀 | `'report.csv'.removesuffix('.csv')` → `'report'`；不匹配就原样返回 |
| `s.lower()`、`s.upper()`、`s.casefold()` | 转小写、大写、忽略大小写比较 | `'Straße'.casefold()` → `'strasse'`；展示时保留原文 |
| `s.find(x)`、`s.index(x)` | 找到子串首次出现的位置 | 找不到时前者返回 `-1`，后者抛 `ValueError`；只判断存在用 `in` |
| `s.replace(old, new)` | 替换固定子串 | `'a.b'.replace('.', '/')` → `'a/b'` |
| `s.split(sep)`、`s.rsplit(sep, 1)` | 按字面量切分、从右只切一次 | `'a.b.log'.rsplit('.', 1)` → `['a.b', 'log']` |
| `s.split()` | 按连续空白拆词，自动略过首尾空白 | `' a  b '.split()` → `['a', 'b']`；传 `' '` 则保留空字段 |
| `s.partition('=')` | 将配置项分成键、分隔符、值 | `'url=a=b'.partition('=')` → `('url', '=', 'a=b')`；无等号则后两项为空串 |
| `sep.join(parts)` | 对应 Java 的 `String.join(sep, parts)`，在分隔符上调用 | `','.join(map(str, [2, 5]))` → `'2,5'`；数字要先转为字符串 |
| `s.splitlines()` | 兼容 `\n`、`\r\n` 逐行拆日志 | `'a\r\nb\n'.splitlines()` → `['a', 'b']` |
| `s.encode('utf-8')`、`data.decode('utf-8')` | 在 `str` 文本与 `bytes` 字节之间转换 | `len('汉')` 是 1，`len('汉'.encode())` 是 3，不能按字符数填 HTTP 字节长度 |

## 速查：re 正则元字符

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `re.split(r'[,;\s]+', s)` | 合并连续的逗号、分号和空白再切分 | `'500, 502;'` → `['500', '502', '']`；与 Java 默认 `split` 不同，保留尾空串 |
| `r'\.'`、`r'\\'` | 用原始字符串把反斜杠交给正则引擎 | 分别匹配一个点、一个反斜杠；普通字符串 `'\b'` 是退格符 |
| `\d`、`\w`、`\s`、`\S` | 十进制数字、单词字符、空白、非空白 | Python 字符串模式默认按 Unicode 匹配；只要 ASCII 数字写 `[0-9]` |
| `[A-Z]`、`[^\]]`、`GET\|POST` | 字符范围、排除字符、分支任选 | `\[([^\]]+)\]` 捕获方括号内的时间 |
| `+`、`*`、`?`、`{n}`、`{m,n}` | 前一项出现至少一次、任意次、至多一次、固定次数、区间次数 | `https?` 接受两种协议；`[0-9]{3}` 要三位数字 |
| `.`、`.*`、`.*?` | 任意非换行字符；贪婪或尽量少取 | 对 `"a" "b"`，`".*"` 吞两段，`".*?"` 首次只取 `"a"` |
| `^`、`$`、`\b` | 起点、终点、单词边界 | `$` 也能停在末尾换行前；`\b` 不是数字专用边界 |
| `re.I`、`re.M`、`re.S`、`re.VERBOSE` | 忽略大小写、让首尾锚点逐行生效、让点跨行、允许排版和注释 | `re.findall(r'error', 'ERROR', re.I)` → `['ERROR']`；详细模式下字面空格可写 `[ ]` |

## 速查：匹配、分组与替换

前三个接口都返回 `Match` 或 `None`。先用 `if m:` 判断成功，再取值。下表 `p` 是模式，`s` 是待处理文本。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `re.search(p, s)` | 任意位置找第一处，类似 Java `find()` | `re.search(r'\d+', 'x12y').group()` → `'12'` |
| `re.match(p, s)` | 只试开头，类似 `lookingAt()` | `re.match(r'\d+', '12x')` 能匹配前两位 |
| `re.fullmatch(p, s)` | 校验整串，对应 `matches()` | `re.fullmatch(r'\d+', '12x')` → `None` |
| `re.compile(p)` | 给反复使用的复杂模式命名 | `rx = re.compile(p)` 后用 `rx.search(s)`；临时模式直接调用模块函数，有缓存 |
| `(...)`、`(?:...)` | 捕获内容、只分组不捕获 | `(?:\.\d+){3}` 把点和数字一起重复，不新增结果列 |
| `m.group()`、`m.group(1)`、`m.groups()` | 取整段、第一个捕获、所有捕获的元组 | `group(0)` 等于 `group()`；重复捕获只留最后一次 |
| `(?P<ip>\S+)`、`m.group('ip')`、`m.groupdict()` | 按名字取字段或导出字典 | 比 Java `(?<ip>...)` 多一个 `P`；匹配到的状态码仍是字符串 |
| `re.findall(p, s)` | 按顺序收集不重叠的匹配，不去重 | 无捕获取整段；一个捕获取该组；多个捕获返回元组列表 |
| `re.finditer(p, s)` | 逐个取 `Match`，不先建结果列表 | `m.start()`、`m.end()` 给出左闭右开区间，`s[m.start():m.end()]` 即整段 |
| `re.sub(p, '#', s)` | 所有命中换成固定串 | `re.sub(r'\d', '#', 'a12')` → `'a##'` |
| `re.sub(p, r'\g<1>0', s)` | 用反向引用保留第一组，再添一个 `0` | Java 用 `$1`；Python 可用 `r'\1'`，但 `r'\10'` 指第十组 |
| `re.sub(p, repl, s)` | 逐次调用函数计算替换值 | `repl` 接收一个 `Match`，返回字符串；未匹配部分原样保留 |

## 经典写法：提取候选 IP，再按用途校验

![正则匹配到的是候选地址。256.1.1.1 外形合规，却过不了每段不超过 255 的检查。](../../web/assets/diagrams/ch10.svg)

```python
import re

IP = re.compile(r'\b[0-9]{1,3}(?:\.[0-9]{1,3}){3}\b')

def valid(ip):
    return IP.fullmatch(ip) is not None and all(int(x) <= 255 for x in ip.split('.'))

print(IP.findall('from 10.0.1.2 to 256.1.1.1'))  # ['10.0.1.2', '256.1.1.1']
print([valid(x) for x in ('10.0.1.2', '256.1.1.1', '10.0.1.2 ')])  # [True, False, False]
print(re.findall(r'\d+(\.\d+){3}', '10.0.1.2'))  # ['.2']
```

最后一行把 `(?:...)` 换成了捕获组，`findall` 就只交回最后一段。白名单按本题规则允许前导零；形状合格再验范围，比把 0–255 拆成多个正则分支更容易审查。

> **Python 思路**：只为控制重复就用非捕获组；需要交给下游的字段才命名。这样改模式时，不会无意间把 `list[str]` 改成 `list[tuple]`。

## 经典写法：用替换模板和回调脱敏

IP 直接拼回网段；手机号用回调切片。中文和数字都属于 `\w`，所以 `电话13812345678` 中间没有 `\b`。这里用前后断言，只排除紧邻其他数字的情况。

```python
import re

text = 'ip=192.168.1.9 电话13812345678 单号138123456789'
net = r'\b(?P<net>[0-9]{1,3}\.[0-9]{1,3})(?:\.[0-9]{1,3}){2}\b'
text = re.sub(net, r'\g<net>.*.*', text)
phone = r'(?<!\d)1[3-9][0-9]{9}(?!\d)'
print(re.sub(phone, lambda m: m.group()[:3] + '****' + m.group()[-4:], text))
# ip=192.168.*.* 电话138****5678 单号138123456789
```

## 速查：f-string 快报排版

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `f'{ip:<16}{n:>5}'`、`f'{title:^10}'` | 左对齐、右对齐、居中 | 宽度是最小值，超长不会截断；前者对应 Java `%-16s%5d` |
| `f'{n:,}'`、`f'{x:.2f}'`、`f'{rate:.1%}'` | 千分位、定点小数、百分比 | `f'{5/11:.1%}'` → `'45.5%'`，不用先乘 100 |
| `f'{n=}'`、`f"{row['ip']}"` | 调试时带出变量名、直接读字典键 | `n = 3` 时前者为 `'n=3'`；内外引号分开兼容 Python 3.11 |

## 例题：从访问日志生成内部审计快报

输入是下方四行日志，采集器可能在行首加标签。统计有效请求、坏行、总字节数、错误率（状态码 ≥ 400）、按码升序的分布和访问量前三的 IP。坏行不进分母；无有效请求时错误率为 `0.0%`，不列排名。

先按行切，再用 `search` 容忍前缀，用 `\Z` 要求字节数后没有杂质。相邻的原始字符串会自动拼接。这里假设来源地址已校验，只解析字段，不重复做白名单检查。

```python
import re
from collections import Counter

LOG = re.compile(
    r'(?<!\S)(?P<ip>[0-9]{1,3}(?:\.[0-9]{1,3}){3}) - - \[(?P<time>[^\]]+)\] '
    r'"(?P<method>[A-Z]+) (?P<path>\S+) HTTP/[0-9.]+" '
    r'(?P<status>[1-5][0-9]{2}) (?P<bytes>[0-9]+)\Z'
)

def report(text):
    codes, ips = Counter(), Counter()
    bad = size = 0
    for line in text.splitlines():
        m = LOG.search(line)
        if not m:
            bad += 1
            continue
        row = m.groupdict()
        codes[int(row['status'])] += 1
        ips[row['ip']] += 1
        size += int(row['bytes'])
    total = codes.total()
    errors = sum(n for code, n in codes.items() if code >= 400)
    rate = errors / total if total else 0.0
    dist = ' '.join(f'{c}×{codes[c]}' for c in sorted(codes))
    lines = [f'有效 {total}，坏行 {bad}，字节 {size:,}，错误率 {rate:.1%}',
             f'状态码：{dist}', 'Top 3 IP:']
    for rank, (ip, n) in enumerate(ips.most_common(3), 1):
        lines.append(f'{rank}. {ip:<16}{n:>5}')
    return '\n'.join(lines)

sample = '''edge 10.0.1.2 - - [10:01] "GET /a HTTP/1.1" 200 1000
broken line
10.0.2.3 - - [10:02] "GET /b HTTP/1.1" 502 50
10.0.1.2 - - [10:03] "GET /c HTTP/1.1" 404 20'''
print(report(sample))
```

预期输出如下。两条错误除以三条有效请求，而不是四行原文。`most_common` 同票按首次出现顺序排。

```text
有效 3，坏行 1，字节 1,070，错误率 66.7%
状态码：200×1 404×1 502×1
Top 3 IP:
1. 10.0.1.2            2
2. 10.0.2.3            1
```

## 自测

**选做**：把例题改成按配置计算告警率。用 `re.split` 拆开 `rule = '500, 502;503,'`，用 `if s` 跳过空片段，再转整数。原样本只有 `502` 命中，应得到 `33.3%`；配置为空串时应为 `0.0%`。

[原作业](./ch10_assignment.py)（均为选练）：`parse_log_line`、`redact_phones`、`build_report` · [展开原讲义](./full.md) · [复习卡](./review.md)
