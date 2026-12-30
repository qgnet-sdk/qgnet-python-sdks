# 青果网络代理 IP · QG.NET Proxy SDK

青果网络（QG.NET）官方短效代理 IP 工具包。按量、弹性和均匀提取用户可以查询余额与地区资源。使用通道提取套餐时，可以查看有多少通道正在使用、哪些代理 IP 即将到期。

[青果网络官网](https://www.qg.net/) · [短效代理接入说明](https://www.qg.net/doc/2140.html) · [接口错误码](https://www.qg.net/doc/1838.html)

## 安装

需要 Python 3.10 或更高版本。基础功能只使用 Python 标准库。

```bash
python -m pip install qgnet-proxy
```

## 通道套餐 · 查看代理 IP 到期情况

从 0.2.0 起，可用命令行查看通道容量，按剩余寿命统计在用的代理 IP。以下命令使用 90 秒作为临近到期的阈值。它只读取通道数和在用列表，不会申请新 IP。

```bash
qgnet-ip-status --within 90
```

按提示输入通道套餐的产品 Key，或在运行环境中设置 `QGNET_KEY`。输出为 JSON，以下是示例数据。

```json
{"channels": {"total": 10, "idle": 7, "used": 3}, "ips": {"total": 3, "expired": 0, "expiring": 1, "remaining": 2}}
```

`expired` 表示按本机时间已过期，`expiring` 表示仍有效且会在阈值内到期，`remaining` 表示剩余时间超过阈值。两个接口分开查询，记录数与通道占用数可能有短暂差异。输出不包含服务地址和产品 Key。

```python
from qgnet_proxy import Client, summarize

channel_client = Client()  # 读取 QGNET_KEY
capacity = channel_client.channels()
print(capacity.used, capacity.total)
print(summarize(channel_client.active(), within=90))
```

[通道提取说明](https://www.qg.net/doc/2139.html) · [查询在用 IP](https://www.qg.net/doc/1847.html) · [查询通道数](https://www.qg.net/doc/1849.html)

## 按量、弹性及均匀套餐 · 查询额度和可用地区

准备短效代理产品的 Key，按控制台要求配置 API 鉴权。下面的示例通过隐藏输入读取 Key，也可以预先设置环境变量 `QGNET_KEY`，然后直接使用 `Client()`。

```python
from getpass import getpass
from qgnet_proxy import Client

client = Client(key=getpass("青果产品 Key: "), timeout=10)
print("剩余可提取数量", client.balance())

for row in client.resources(available_only=True)[:5]:
    print(row.area_code, row.area, row.isp)
```

以上代码仅查询信息。不同产品的 `balance()` 返回值有不同含义。

| 提取模式 | 返回值 | 接口说明 |
| --- | --- | --- |
| 按量提取 | 产品剩余 IP 数量 | [按量余额](https://www.qg.net/doc/1852.html) |
| 弹性提取 | 当日剩余可提取数量 | [弹性余额](https://www.qg.net/doc/2256.html) |
| 均匀提取 | 当前自然分钟剩余可提取数量 | [均匀余额](https://www.qg.net/doc/2260.html) |

## 提取一条代理

**调用 `extract()` 可能消耗套餐额度。** 下面沿用上一步的 `client`。如需指定地区，可把 `area` 设为实际可用的六位地区码，例如 `area=350500`。

```python
items = client.extract(num=1)
for proxy in items:
    print(proxy.area, proxy.isp, proxy.deadline.isoformat())
    if not proxy.is_expired():
        print("可用的代理服务地址", proxy.server)
```

| 参数 | 默认值 | 作用 |
| --- | --- | --- |
| `num` | `1` | 本次要提取的数量，实际数量以返回列表为准 |
| `area` | `None` | 指定地区，可传入单个地区码、列表或逗号分隔的字符串 |
| `area_ex` | `None` | 排除地区，格式与 `area` 相同 |
| `isp` | `0` | 0 不限，1 电信，2 移动，3 联通 |
| `distinct` | `False` | 设为 `True` 时排除已在使用的 IP 资源 |

用 `server` 连接代理，`proxy_ip` 表示实际出口 IP。SDK 将接口返回的无时区时间按北京时间（UTC+8）解析。`is_expired()` 根据本机时钟判断是否到期，不检测网络连通性。

## 配合 Requests 使用

如需发送 HTTP 请求，可安装可选依赖。

```bash
python -m pip install "qgnet-proxy[requests]"
```

以下示例复用刚才的 `items`，不会再次申请代理。使用前请完成代理白名单授权，并将地址换成你有权访问的 HTTPS 服务。

```python
import requests

if items and not items[0].is_expired():
    proxies = items[0].as_requests_proxies()
    response = requests.get("https://example.com/", proxies=proxies, timeout=10)
    print(response.status_code)
```

使用代理账号密码授权时，向 `as_requests_proxies(username=..., password=...)` 传入代理凭据。产品 Key 用于青果 API 鉴权。请勿将 Key、代理凭据或包含凭据的代理地址写入日志或提交到代码仓库。

## 异常处理

```python
from qgnet_proxy import APIError, ResponseError, TransportError

try:
    remaining = client.balance()
except APIError as exc:
    print(exc.code, exc.status, exc.request_id)
except TransportError:
    print("网络请求失败，请检查网络或超时设置。")
except ResponseError:
    print("响应格式异常，请核对服务状态。")
```

- `API_AUTH_DENY` 表示 API 鉴权未通过，请检查控制台的授权设置。
- `NO_RESOURCE_FOUND` 表示当前条件下资源不足，可先查询可用地区和运营商。
- `REQUEST_LIMIT_EXCEEDED` 表示请求过于频繁，请降低请求频率。

SDK 不自动重试。提取请求超时时，服务端可能已扣减额度，请先核对剩余数量。排查问题时可向技术支持提供 `request_id`。

## English quick start

On a channel plan, run `qgnet-ip-status --within 90` to see channel usage and expiry counts without allocating new IPs. The following quota example is for metered plans.

The official QG.NET Python SDK supports short-lived HTTP proxy plans on `share.proxy.qg.net`. Install `qgnet-proxy` on Python 3.10 or later. Set `QGNET_KEY` privately to your product key and configure API authorization in the QG.NET console.

```python
from qgnet_proxy import Client

client = Client()
print(client.balance())
for region in client.resources(available_only=True)[:5]:
    print(region.area_code, region.area, region.isp)
```

The quota window depends on your plan. Call `client.extract(num=1)` only when you need a proxy, as this may consume quota. Connect to `proxy.server` and check `proxy.is_expired()` before use. Deadlines are interpreted as UTC+8. No request is retried automatically.

[Extraction parameters](https://www.qg.net/doc/1851.html) · [Available regions](https://www.qg.net/doc/1853.html) · [Response fields](https://www.qg.net/doc/1839.html)
