<p align="center"><img src="assets/logo.png" alt="RedAPI" width="300"></p>

<h1 align="center">RedAPI</h1>

<p align="center">红石与投影社区的<strong>大一统接口</strong> —— 七个来源，一套字段</p>

<p align="center">
  <a href="https://github.com/DFFurina/RedAPI/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/DFFurina/RedAPI/ci.yml?branch=main&logo=github&style=flat-square" alt="build"></a>
  <a href="https://github.com/DFFurina/RedAPI/blob/main/LICENSE"><img src="https://img.shields.io/github/license/DFFurina/RedAPI?style=flat-square" alt="license"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white" alt="python">
  <img src="https://img.shields.io/badge/rust-reqwest%200.11-dea584?style=flat-square&logo=rust&logoColor=white" alt="rust">
  <img src="https://img.shields.io/badge/条目-18k%2B-3fb950?style=flat-square" alt="items">
  <a href="https://github.com/DFFurina/RedAPI-Library"><img src="https://img.shields.io/badge/投影库-10049%20files-e8543f?style=flat-square" alt="library"></a>
</p>

> 想找一张活塞门投影，得记住五个网站、三套翻页参数、四种字段名，最后还有两个站要登录。
> RedAPI 把这些差异收进适配器，上层只需要认 `/v1/items` 一个口子。

---

## 为什么会有这个

我在给 [RTLauncher](https://github.com/cqw-acq/RTLauncher_new) 接投影站，第一个站写了半天解析，第二个站发现字段名全不一样，第三个站的分页是 `pageNum` 不是 `page`，第四个站干脆把附件塞在正文 HTML 里……

**每加一个站就要改一次启动器**，这事儿不对。所以我把它拆成一层服务：站点怎么翻页、怎么拼 URL、下载走哪条链路，全关在 `redapi/adapters/` 里；启动器只管说"我要活塞门的投影"，拿回来的是同一套结构。

顺带把自己攒的 10049 个投影也挂上去，变成一个能直接查的库。

## 现在它能做什么

```bash
curl -s 'http://127.0.0.1:8787/v1/items?q=活塞门&limit=2'
```

```json
{
  "items": [
    {
      "uid": "redstonearchive:e597013b-673f-44ea-9cad-d3095b2fea7d",
      "source": "redstonearchive",
      "title": "《与门》",
      "category": "机械与装置",
      "tags": ["活塞门"],
      "dim": { "x": 16, "y": 15, "z": 8 },
      "block_count": 1024,
      "game_version": "1.21.8",
      "download_url": "https://www.redstonearchive.top/api/doors/e597013b-.../file/close",
      "author": "xs_xs",
      "page_url": "https://www.redstonearchive.top/gallery/e597013b-..."
    }
  ],
  "total": 214, "page": 1, "limit": 2, "has_more": true
}
```

尺寸、方块数是各站自己解析出来的，不是估的。MCS 那边连材料清单都给。

## 七个来源

| id | 来源 | 条目 | 拿到手的东西 |
|:---|:---|:---:|:---|
| `mcschematic` | [MCS 蓝图站](https://www.mcschematic.top/blueprints?acquisition=free) | 4865 | 直链 litematic + 材料清单 |
| `mcimg` | [MCIMG](https://mcimg.com/category/1) | 1694 | 附件直链，论坛帖子形式 |
| `redstonearchive` | [红石档案馆](https://www.redstonearchive.top/gallery) | 214 | nbt 结构，开关两个状态 |
| `redenmc` | [RedenMC](https://redenmc.com/zh_cn/litematica) | 1522 | 按尺寸现场生成的投影 |
| `openstmc` | [OpenST](https://openstmc.com/archive) | 94 | 打包 rar |
| `konata` | [刻萌百科](https://www.konata.cn/wiki/category/tools/) | 171 | 生电教程正文，Markdown |
| `library` | [投影库](https://github.com/DFFurina/RedAPI-Library) | 10049 | 仓库里的 litematic |

**全部免登录、免费、实时抓。** 没有 key，没有代理池，不需要注册任何账号。

> 唯一的例外是 RedenMC 的成品——它把生成好的文件放在夸克网盘，匿名下不了。详见[已知问题](#已知问题)。

## 跑起来

```bash
git clone https://github.com/DFFurina/RedAPI.git
cd RedAPI
pip install -e .
redapi
```

打开 <http://127.0.0.1:8787> 是调用手册，`/docs` 是自动生成的 OpenAPI，可以直接点着调。

依赖只有 `fastapi` + `httpx` + `pydantic`。跑在 Windows / Linux / macOS 都行，Python 3.10 以上。

### 配置

全靠环境变量，一个配置文件都没有：

| 变量 | 默认 | 干什么的 |
|:---|:---|:---|
| `REDAPI_TOKEN` | 空 | 设了就要求 `Authorization: Bearer`，对外暴露必须设 |
| `REDAPI_LIBRARY` | 空 | 投影库本地 clone 的路径，设了就不走网络 |
| `REDAPI_RATE_PER_MIN` | `240` | 单 IP 每分钟请求上限 |
| `REDAPI_MAX_DOWNLOAD` | `128M` | 单次代取文件的体积上限 |
| `REDAPI_ALLOWED_HOSTS` | 空 | 追加出站白名单，逗号分隔 |
| `REDAPI_GH_MIRRORS` | 见 [docs/MIRRORS.md](docs/MIRRORS.md) | 换 GitHub 镜像顺序 |
| `REDAPI_QUARK_COOKIE` | 空 | 有夸克账号的话能解开 RedenMC 的直链 |
| `REDAPI_KONATA_DIRECT` | 空 | 设 `1` 让百科走直连而不是读取代理 |

## 接口

| 方法 | 路径 | 说明 |
|:---|:---|:---|
| `GET` | `/v1/items` | 列表 / 搜索，不带 `source` 时跨源归并 |
| `GET` | `/v1/items/{uid}` | 详情 |
| `GET` | `/v1/items/{uid}/download` | 代理下载，镜像挂了自动换下一个 |
| `GET` | `/v1/items/{uid}/preview` | 预览图 |
| `GET` | `/v1/items/{uid}/source` | 内容在哪，区分"能直接下"和"要去网盘点" |
| `GET` | `/v1/categories` | 分类 |
| `GET` | `/v1/wiki/articles` | 百科条目 |
| `GET` | `/v1/wiki/articles/{id}` | 条目正文 |
| `GET` | `/v1/sources` | 各来源能力清单 |
| `GET` | `/v1/health` | 存活与运行模式 |

`uid` 统一是 `来源:id`，比如 `mcschematic:01a24793-…`、`library:全部的景观树`。

`/v1/items` 收的参数：`source`、`q`、`category`、`sort`、`format`、`page`、`limit`（≤200）。
不适用的参数各源会自己忽略——**除了 MCS，它对未知 query 直接 400**，这个坑写在 [docs/API.md](docs/API.md) 里了。

## Rust 接入

`rust/redapi` 是独立 crate，`reqwest 0.11` + `rustls`，跟 RTLauncher 的 `src-tauri` 版本对得上，不会因为 TLS 后端打架。

```toml
[dependencies]
redapi = { path = "vendor/redapi" }
```

```rust
let c = redapi::Client::local()?;

let p = c.items(&redapi::ItemQuery::new().q("世吞").limit(10)).await?;
for it in &p.items {
    println!("{} | {:?}", it.title, it.dim);
}

// 下载，带进度
c.download_with_progress(&it.uid(), "dl/a.litematic", |p| {
    println!("{:.0}%", p.ratio() * 100.0);
}).await?;
```

有的条目下不了（在网盘上），先问一句再决定是下载还是甩给浏览器：

```rust
let loc = c.source(&it.uid()).await?;
if loc.needs_browser() { open_url(&loc.url) } else { c.download_to(&it.uid(), path).await?; }
```

完整用法和 Tauri command 示例在 [docs/RUST.md](docs/RUST.md)。

## 投影库

10049 个 `.litematic`，13 个分组，417 MB，单独一个仓库：[**RedAPI-Library**](https://github.com/DFFurina/RedAPI-Library)。

不放主仓库是因为它一 clone 就 400MB，把代码仓库撑得没法用。现在主仓库只有 `~/` 级别的体积，库是按需取的：

```bash
# 全都要
git clone https://github.com/DFFurina/RedAPI-Library.git

# 只要一个文件——路径就是仓库里的相对路径
https://raw.githubusercontent.com/DFFurina/RedAPI-Library/main/f房屋,建筑大类/xxx.litematic
```

本机有 clone 的话设 `REDAPI_LIBRARY` 指过去，走本地磁盘；没有就按镜像链去取，`raw` 挂了自动换 jsDelivr，再挂换反代。镜像实测记录在 [docs/MIRRORS.md](docs/MIRRORS.md)。

`index.json` 里的尺寸和方块数是我手写了个 NBT 读取器从每个文件头里读的。**标题一律用文件名**——那批文件的 `Metadata.Name` 里塞满了上传者的引流文案，有一百多字，拿来当标题没法看；原文留在 `meta_title` 里没丢。

## 安全

默认配置是"跑在本机给启动器用"：

- 只听 `127.0.0.1`，不主动开外网；
- 出站有**域名白名单**，还会查 DNS 结果，挡掉解析到内网的域名（SSRF）；
- 代取的文件有**体积上限**，超了直接断开；
- 静态文件走 `resolve` + 前缀校验，`../` 出不去；
- 单 IP 限流 240 次/分钟；
- 响应头带 `nosniff` / `no-referrer` / `X-Frame-Options: DENY`。

要对外开，先设 `REDAPI_TOKEN`，再套一层反代做 TLS——**别直接把 8787 开到公网**。

## 已知问题

- **RedenMC 的成品在夸克网盘**。接口 302 过去匿名下不了（`401 require login`，客人只放单张图片）。所以它的 `/download` 会给 502 并说明原因，`/source` 返回 `kind=pan` 加分享链接。有夸克账号就设 `REDAPI_QUARK_COOKIE`。
- **RedenMC 是生成器不是仓库**。投影按 `xSize`/`zSize` 现场算，条件只有 `max()`/`min()`/`mod()` 三种写法。适配器挑了一个合法尺寸填进 `extra.generated_size`，想换尺寸改 `download_url` 的 query 就行。
- **刻萌百科对本机 IP 直接 RST**（不是 403，是连接重置）。默认走 `r.jina.ai` 读 Markdown，免费额度有限别刷。
- **OpenST 会 429**。归档页读一次缓存在进程里，翻页不再回源。
- **跨源归并按 `created_at` 倒序**，各站时间格式不统一，只适合看个大概。要准就指定 `source`。
- 预览图是上游转发的，MCS 是 webp，MCIMG 是 png，没统一。

## 致谢

- [MCS 蓝图站](https://www.mcschematic.top/) —— 公开了一套 `/api/v1`，字段给得比谁都全
- [MCIMG](https://mcimg.com/) —— 附件直链没设防，省了很多事
- [红石档案馆](https://www.redstonearchive.top/) —— nbt 结构开放下载，还带了开关双状态
- [RedenMC](https://redenmc.com/) —— zly2006 的投影生成器，思路挺聪明的
- [OpenST](https://openstmc.com/) —— 开源生电库，数据全 SSR 在页面里
- [刻萌百科](https://www.konata.cn/wiki/) —— 写得最认真的中文生电教程之一
- [RTLauncher](https://github.com/cqw-acq/RTLauncher_new) —— 这套接口一开始就是为了给它接投影
- [RSSHub](https://github.com/DIYgod/RSSHub) —— README 的排版是照着它学的
- 投影合集来源：[BV1AkkwBDEwf](https://www.bilibili.com/video/BV1AkkwBDEwf/)

## 许可

MIT。抓来的数据和投影版权归各站与原作者，这个仓库只做接口聚合，不主张任何权利。
`library/` 里那些文件的作者在文件名里写了好几遍「纯免费分享，付费购买请退款并举报」——尊重一下。
