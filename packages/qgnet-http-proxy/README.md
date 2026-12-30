# 青果网络全球 HTTP 代理 · QG.NET Global HTTP Proxy

查询青果网络全球 HTTP 代理的国家和地区资源，查看在用地址与通道容量。需要新地址时，可按国家代码或青果地区码申请代理，直接生成 Python Requests 的连接配置。

[青果网络](https://www.qg.net/) · [全球 HTTP 接口说明](https://www.qg.net/doc/2262.html) · [国家资源](https://www.qg.net/doc/2178.html)

## 安装

Python 3.10 及以上版本。基础功能只依赖标准库。若还需要 Requests，可改用 `python -m pip install "qgnet-http-proxy[requests]"`。

```
python -m pip install qgnet-http-proxy
```

## 哪些地区当前可用？

以下代码只读取地区资源。请使用全球 HTTP 产品 Key，按控制台要求完成 API 鉴权。生产环境可通过 `QGNET_HTTP_KEY` 提供 Key，并调用 `Client()`。

```python
from getpass import getpass
from qgnet_http_proxy import Client

client = Client(key=getpass("全球 HTTP 产品 Key: "), timeout=10)
for row in client.countries(available_only=True)[:5]:
    print(row.country, row.area_code, row.area)
```

例如，返回记录中的 `US` 和 `990100` 是同一地区的两种编码。可用性以实际查询为准。

## 查看现有连接和剩余容量

以下示例沿用上面的客户端。通道提取模式可使用 `active()` 查看已分配的代理，`capacity()` 适用于支持查询通道数的不限流量套餐。

```python
current = client.active()
ready = [ip for ip in current if not ip.is_expired()]
print("有效地址数", len(ready))
limits = client.capacity()
print("空闲通道数", limits.idle, "总通道数", limits.total)
```

| 需要的结果 | 对应字段 |
| --- | --- |
| 可连接的主机与端口 | `server` |
| 出口 IP | `proxy_ip` |
| 资源所属地区 | `area` |
| 到期时间 | `deadline`，按北京时间 UTC+8 解析 |

## 按需申请一条地址

**调用 `acquire()` 可能占用通道或消耗额度。** 先查询已有资源，根据业务需要决定是否申请。以下示例适用于支持 API 提取的全球 HTTP 套餐。

```python
from qgnet_http_proxy import ProxyError

try:
    endpoints = client.acquire(num=1, area="US")
    if endpoints and not endpoints[0].is_expired():
        proxies = endpoints[0].as_requests_proxies()
        print("可供 Requests 使用的协议", sorted(proxies))
except ProxyError as exc:
    print(exc.code, exc.request_id)
```

将 `proxies` 传给 Requests 的同名参数。如需代理账号认证，可调用 `as_requests_proxies(username=..., password=...)`。该映射可能包含代理密码，请勿输出映射值。API Key 与代理登录凭据分别使用。

`area` 与 `exclude` 均接受两位字母代码、六位地区码或代码列表。请求超时后请先查询已分配的地址，客户端不会自动重试。使用隧道产品时，请按控制台的固定入口配置连接。

## English

The QG.NET global HTTP proxy client lists available markets, active endpoints and channel capacity. Call `countries(available_only=True)` to discover supported codes. Only `acquire()` requests new endpoints and may consume quota. Keep proxy credentials and product keys out of logs. Use proxies only for authorized services.

[Active IPs](https://www.qg.net/doc/2177.html) · [Channels](https://www.qg.net/doc/2179.html) · [Allocation](https://www.qg.net/doc/2176.html)
