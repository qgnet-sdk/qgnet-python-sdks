# 青果网络隧道代理 · QG.NET Tunnel Proxy

用青果网络会员中心提供的固定入口配置 Python Requests，在本机检查隧道地址、会话参数和 IP 白名单。工具本身不会访问网络、申请代理 IP 或修改白名单。

[青果网络](https://www.qg.net/) · [Python 接入说明](https://www.qg.net/doc/1879.html) · [隧道代理](https://www.qg.net/doc/1939.html) · [全球 HTTP 隧道](https://www.qg.net/doc/1940.html)

## 安装与离线试用

适用于 Python 3.10 及以上版本。基础功能只依赖标准库。

```bash
python -m pip install qgnet-tunnel-proxy
```

下面以保留示例域名演示白名单授权模式，无需真实凭据即可运行。实际接入时，将地址替换成你在青果会员中心核对过的隧道主机和端口。

```python
from qgnet_tunnel_proxy import Tunnel

tunnel = Tunnel("tunnel.example:8080")
proxies = tunnel.as_requests_proxies()
print(sorted(proxies))  # ['http', 'https']
```

## 从环境读取隧道参数

| 环境变量 | 填写内容 |
| --- | --- |
| `QGNET_TUNNEL_SERVER` | 必填，格式为 `主机:端口`，不带协议或路径 |
| `QGNET_TUNNEL_USER` | 用账号认证时填写隧道用户名 |
| `QGNET_TUNNEL_PASSWORD` | 隧道密码，与用户名同时设置 |

如使用 IP 白名单授权，请把用户名和密码两个变量都留空（不设置）。仅向控制台确认过的入口提供代理凭据。不要将连接地址中的凭据、产品 Key 或网站密码写入日志。

```python
from qgnet_tunnel_proxy import Tunnel

entry = Tunnel.from_env()
config = entry.as_requests_proxies()
```

如需发送请求，安装 `python -m pip install "qgnet-tunnel-proxy[requests]"`，将 `config` 作为 Requests 的 `proxies` 参数传入。请只访问已获授权的服务，并自行设置超时。

## 同一业务会话与地区配置

在支持对应模式的套餐上，可以使用下列两种互斥设置。两种设置都需要隧道账号密码。CLI 只验证本地格式，实际可用时长、可选地区与服务权限以套餐为准。

| 场景 | 调用示例 |
| --- | --- |
| 普通模式下标记同一会话 | `entry.as_requests_proxies(channel="order-1", ttl=20)` |
| 全球 HTTP 隧道按青果地区码配置 | `entry.as_requests_proxies(area=990100)` |

`ttl` 单位是秒。请用不含个人信息的会话标签，避免把客户身份写进代理地址。

## 核对 IP 白名单

把期望的公网出口 IP 与[查询白名单接口](https://www.qg.net/doc/180.html)返回的完整 JSON 在本地对比。工具会规范化 IPv4 和 IPv6 写法，并拒绝计数不匹配的快照。

```python
from qgnet_tunnel_proxy import compare_allowlist

snapshot = {"Code": 0, "Num": 1, "Data": ["192.0.2.10"]}
diff = compare_allowlist(["192.0.2.10", "192.0.2.11"], snapshot)
print(diff.matches)  # False
print(len(diff.missing))  # 1
```

## 在部署前检查

设置入口变量后可运行第一条命令。第二条命令还需要两个本地文件。将白名单响应保存到 `snapshot.json`，期望 IP 每行一个写入 UTF-8 文本文件 `expected.txt`。

```bash
qgnet-tunnel-check
qgnet-tunnel-check --snapshot snapshot.json --expected expected.txt
```

命令行只显示认证方式和差异数量。退出码 0 表示本地检查通过，1 表示存在白名单差异，2 表示配置或文件有误。离线检查无法确认服务器连通性。

## English

Build Requests settings from a fixed QG.NET tunnel endpoint. Supply the server as `host:port` and set both credentials only for account authentication. Use `qgnet-tunnel-check` to validate local settings and compare a saved IP allowlist with expected entries. The utility makes no network calls. Keep the returned proxy mapping private.
