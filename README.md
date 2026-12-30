# 青果网络（QG.NET）Python SDKs

青果网络官方 Python SDK 集合，与 PyPI 上的三个项目对应。

| 项目 | PyPI | 用途 |
| --- | --- | --- |
| qgnet-proxy | https://pypi.org/project/qgnet-proxy/ | 短效代理 IP 的额度、地区、通道和到期统计 |
| qgnet-http-proxy | https://pypi.org/project/qgnet-http-proxy/ | 全球 HTTP 代理的国家资源、已分配地址和 Requests 配置 |
| qgnet-tunnel-proxy | https://pypi.org/project/qgnet-tunnel-proxy/ | 固定隧道入口、Requests 配置和 IP 白名单离线核对 |

## 目录

    packages/
    ├── qgnet-proxy/
    ├── qgnet-http-proxy/
    └── qgnet-tunnel-proxy/

每个目录都是独立的 Python 分发项目，包含自己的 pyproject.toml、README 和测试。

## 本地测试

    python -m pip install build pytest
    python -m pip install -e packages/qgnet-proxy
    python -m pip install -e packages/qgnet-http-proxy
    python -m pip install -e packages/qgnet-tunnel-proxy
    python -m pytest packages/qgnet-proxy/tests packages/qgnet-http-proxy/tests packages/qgnet-tunnel-proxy/tests

## 自动化

- 每次推送和 Pull Request 运行三个项目的测试与构建。
- 只有推送与项目对应的版本标签时，才进入 PyPI 发布工作流，例如 qgnet-proxy-v0.3.0。
- PyPI 发布工作流使用 Trusted Publishing。正式启用前，需要在三个 PyPI 项目中登记这个仓库和发布工作流。

请先在目标包的 pyproject.toml 中更新版本号，再创建对应的新版本标签。标签格式为 qgnet-proxy-v版本、qgnet-http-proxy-v版本 或 qgnet-tunnel-proxy-v版本。不要重复发布已经存在的版本。

## 凭据

不要把 PyPI Token、代理产品 Key、账号密码、恢复码或包含凭据的配置提交到仓库。
