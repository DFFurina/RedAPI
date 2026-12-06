# GitHub 镜像实测

投影库单独放在 `DFFurina/RedAPI-Library`，主服务要能取到它里面的文件。国内直连
`raw.githubusercontent.com` 时灵时不灵，所以配了一串镜像按顺序试。

## 测法

拿一个公开仓库的 README 挨个请求，看 HTTP 状态和返回长度。2026-12 实测：

| 镜像 | 模板 | 结果 |
|:---|:---|:---|
| `raw` | `https://raw.githubusercontent.com/{repo}/{ref}/{path}` | ✅ 200 |
| `jsdelivr` | `https://cdn.jsdelivr.net/gh/{repo}@{ref}/{path}` | ✅ 200 |
| `gh-proxy` | `https://gh-proxy.com/https://raw.githubusercontent.com/...` | ✅ 200 |
| `ghfast` | `https://ghfast.top/https://raw.githubusercontent.com/...` | ✅ 200 |
| `ghproxy.net` | 同上 | ❌ 500 |
| `gitmirror` | `raw.gitmirror.com` | ❌ 域名解析不到 |
| `moeyy` | `github.moeyy.xyz` | ❌ 域名解析不到 |
| `ghproxy.cc` | 同上 | ❌ 域名解析不到 |
| `ghp.ci` | 同上 | ❌ 域名解析不到 |
| `llkk` | `gh.llkk.cc` | ❌ 连接超时 |

能用的四个就是 `redapi/gh.py` 里 `_MIRRORS` 的默认顺序。

## 顺序为什么这么排

1. **raw** —— 官方源，最快，而且没有体积限制；
2. **jsdelivr** —— Cloudflare CDN，国内通常能通，但**单文件限 20 MB**；
3. **gh-proxy** / **ghfast** —— 反代，兜底用，偶尔抽风。

投影库里最大的文件 31 MB（帝国级歼星舰），jsDelivr 会拒。所以不能把 jsDelivr 排第一。

## 失效处理

每个镜像有自己的健康状态：请求失败就进 **5 分钟冷却**，期间直接跳过；冷却结束自动复活。
所以某一段时间 raw 挂了不会每次都白等一轮超时。

```python
# redapi/gh.py
COOLDOWN = 300.0
_state: dict[str, float] = {}
```

`/v1/health` 会带上当前镜像清单，方便排查。

## 自己换

`REDAPI_GH_MIRRORS` 用 `名字=模板` 的形式，逗号分隔，整体替换默认列表：

```bash
REDAPI_GH_MIRRORS="raw=https://raw.githubusercontent.com/{repo}/{ref}/{path},\
jsdelivr=https://cdn.jsdelivr.net/gh/{repo}@{ref}/{path}"
```

模板里能用的占位符：`{repo}`、`{ref}`、`{path}`。

## 不放心镜像的话

clone 一份到本地，设 `REDAPI_LIBRARY` 指过去，就完全不碰网络了：

```bash
git clone https://github.com/DFFurina/RedAPI-Library.git D:\RedAPI-Library
set REDAPI_LIBRARY=D:\RedAPI-Library
```

本地模式下 `index.json` 和投影文件都直接读盘，也不写 `~/.cache/redapi` 的缓存。
