# Ch21 · 认证与授权：密码哈希、JWT 与 FastAPI 权限检查

Bob 能打开自己的订单，换个订单号就能看别人的订单吗？**认证**确认你是谁，**授权**判断你能否对这条记录执行这个操作。

签名 JWT 让多实例无需共享 Session 就能验票，但客户端删票不等于服务端撤销。可用短期访问令牌配合刷新令牌换发；要立即撤销某张票，需按 `jti` 查撤销表等有状态机制。

![无票、令牌无效或账号已注销都返回 401；bob 能读自己的订单 7，但读 carol 的订单 8 会收到 403。](../../web/assets/diagrams/ch21.svg)

## 速查：注册与密码校验

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `password.encode("utf-8")` | 转成 bcrypt 所需的字节 | bcrypt 5 哈希上限 72 **字节**，超长应拒绝而非截断 |
| `bcrypt.gensalt(rounds=12)` | 生成随机盐，指定慢哈希成本 | 成本加 1，工作量约翻倍；普通 SHA-256 太快，不适合存密码 |
| `bcrypt.hashpw(raw, salt)` | 生成包含成本、盐的哈希 | 返回 `bytes`，存文本列用 `.decode("ascii")` |
| `bcrypt.checkpw(raw, stored)` | 用已有哈希核对密码 | 文本列先 `.encode("ascii")`；不符返回 `False`，坏哈希可能抛 `ValueError` |

## 速查：签发与校验 JWT

`header.payload.signature` 三段分别是算法与类型、声明（claims）、签名。HS256 对前两段连同分隔点做 HMAC。Base64URL 编码不保密，别放密码或哈希。Bearer 令牌谁持有谁就能用，只走 HTTPS，不记日志。

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `os.environ["SECRET_KEY"]` | 读取部署时注入的高熵密钥 | HS256 签发、验证共用密钥，能验的服务也能签 |
| `claims = data.copy()` | 避免改调用方字典 | `sub` 用稳定的字符串用户 ID；`role` 只是签发时的快照 |
| `datetime.now(UTC) + timedelta(minutes=30)` | 算过期时间 `exp` | 用带时区的 UTC，别用本地 `datetime.now()` |
| `jwt.encode(claims, key, algorithm="HS256")` | 签发 JWT 字符串 | `python-jose` 会把 `exp` 从日期时间转成时间戳 |
| `jwt.decode(token, key, algorithms=["HS256"])` | 验签并检查已有的 `exp` | 服务端固定算法；`issuer`、`audience` 限定谁签发、签给谁 |
| `options={"require_exp": True}` | 传给 `decode` 强制过期声明存在 | 光检查是否过期不拒绝缺少 `exp` 的票 |
| `except JWTError:` | 处理过期、验签失败等错误 | 转成 401，别把数据库故障也算成认证失败 |

## 速查：FastAPI 依赖与旧登录接口

| 写法 | 解决什么问题 | 例子或边界 |
|---|---|---|
| `HTTPBearer()` | 提取 `Authorization: Bearer <token>` | `.credentials` 是令牌；不验 JWT |
| `Depends(current_user)` | 给 `/me` 注入已认证用户 | 依赖抛异常，端点不执行 |
| `Depends(require_admin)` | 给 `/admin/stats` 加角色授权（RBAC） | 嵌套依赖 `current_user`，非管理员抛 403；也可细分至 `refund:approve` |
| `HTTPException(401, headers={"WWW-Authenticate": "Bearer"})` | 缺有效凭证时抛出 | 已认证但无权则 `raise HTTPException(403)` |
| `form: OAuth2PasswordRequestForm = Depends()` | 解析旧密码流表单 `username`、`password` | 需 `python-multipart`；发 `application/x-www-form-urlencoded` 而非 JSON，否则 422 |
| `OAuth2PasswordBearer(tokenUrl="token")` | 声明旧密码流并提取令牌字符串 | `tokenUrl` 供 `/docs` 使用，不创建接口、不验签 |

**仅供历史兼容**：原作业 `POST /token` 查无账号与密码错误统一返回同一条 401，避免泄露注册状态；成功返回 `{"access_token": token, "token_type": "bearer"}`。RFC 9700 §2.4 已禁止密码授权。新交互式登录用 OpenID Connect 授权码流配合 PKCE，由身份提供方收密码。

## 经典写法：注册时只保存哈希，响应只选公开字段

对应 Spring 的 `BCryptPasswordEncoder.encode/matches`。直接用 `bcrypt` 避开旧 `passlib` 兼容问题。盐每次随机，不能重新加盐后比较哈希。

```python
import bcrypt

users = {}

def register(name, password):
    if name in users:
        raise ValueError("用户名已注册")
    raw = password.encode("utf-8")
    if not 1 <= len(raw) <= 72:
        raise ValueError("密码长度须为 1 到 72 字节")
    public = {"username": name, "role": "user"}
    users[name] = {**public, "hashed_password": bcrypt.hashpw(raw, bcrypt.gensalt())}
    return public

print(register("bob", "sample-pass"))  # {'username': 'bob', 'role': 'user'}
stored = users["bob"]["hashed_password"]
print(bcrypt.checkpw(b"sample-pass", stored), bcrypt.checkpw(b"wrong", stored))  # True False
```

公开注册由服务端指定普通角色。生产把内存字典换成数据库，用户名加唯一约束，避免并发注册时两次预查都通过。

## 例题：有令牌就能读任意订单吗？

订单 7 属于 `bob`，8 属于 `carol`。普通账号只能读自己的，`alice` 是管理员，可读全部。依次请求：无票读 7、Bob 持过期票读 7、Bob 读 7、Bob 读 8、Alice 读 8。预期状态码为 `[401, 401, 200, 403, 200]`。

用临时密钥签票，`TestClient` 进程内发请求。先取当前角色，再按路径参数查**服务端记录的归属**，不信客户端自报的所有者。

```python
from datetime import UTC, datetime, timedelta
from secrets import token_bytes
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.testclient import TestClient
from jose import JWTError, jwt

app = FastAPI()
bearer = HTTPBearer()
key = token_bytes(32)
roles = {"bob": "user", "carol": "user", "alice": "admin"}
owners = {7: "bob", 8: "carol"}

def ticket(uid, minutes=15):
    exp = datetime.now(UTC) + timedelta(minutes=minutes)
    claims = {"sub": uid, "exp": exp, "iss": "mall", "aud": "orders"}
    return jwt.encode(claims, key, algorithm="HS256")

def current_user(auth: HTTPAuthorizationCredentials = Depends(bearer)):
    denied = HTTPException(401, "无效凭证", headers={"WWW-Authenticate": "Bearer"})
    try:
        claims = jwt.decode(
            auth.credentials, key, algorithms=["HS256"], issuer="mall", audience="orders",
            options={"require_exp": True, "require_sub": True, "require_aud": True},
        )
    except JWTError:
        raise denied from None
    uid = claims["sub"]
    if uid not in roles:
        raise denied
    return uid, roles[uid]

def readable_order(order_id: int, user=Depends(current_user)):
    uid, role = user
    if order_id not in owners:
        raise HTTPException(404, "订单不存在")
    if role != "admin" and owners[order_id] != uid:
        raise HTTPException(403, "无权查看")
    return {"id": order_id, "owner": owners[order_id]}

@app.get("/orders/{order_id}")
def read_order(order=Depends(readable_order)):
    return order

bob = ticket("bob")
cases = [(7, None), (7, ticket("bob", -1)), (7, bob), (8, bob), (8, ticket("alice"))]
with TestClient(app) as client:
    codes = []
    for oid, token in cases:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        codes.append(client.get(f"/orders/{oid}", headers=headers).status_code)
    print(codes)
```

> **Python 思路**：把函数本身交给 `Depends`，由 FastAPI 逐层注入结果，不靠 `SecurityContextHolder` 隐式取用户。若订单存在性也需保密，无权和不存在可统一返回 404。

## 自测

**选做 Lab**：在例题中先保存 `alice = ticket("alice")`，再将 `roles["alice"]` 改为 `"user"`，用这张旧票读订单 8；随后删除该账号再读一次。验收：依次得到 `403`、`401`，后一次响应头 `WWW-Authenticate` 为 `Bearer`。

选练：`register_user`、`create_access_token`、`require_admin` · [原作业](./ch21_assignment.py) · [展开原讲义](./full.md) · [复习卡](./review.md)
