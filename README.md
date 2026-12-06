<div align="center">
  <img src="assets/logo.png" width="160" />
  <h1>RedAPI</h1>
  <p><b>把六个投影/生电站点收成一套接口。</b><br/>
  一个 <code>/v1/items</code> 查全网投影，外加 10049 个文件的自建库。</p>
  <a href="https://github.com/DFFurina/RedAPI/actions/workflows/ci.yml"><img alt="ci" src="https://img.shields.io/github/actions/workflow/status/DFFurina/RedAPI/ci.yml?branch=main&style=flat-square&label=ci&logo=github"></a>
  <a href="https://github.com/DFFurina/RedAPI/stargazers"><img alt="stars" src="https://img.shields.io/github/stars/DFFurina/RedAPI?style=flat-square&logo=github&label=stars"></a>
  <a href="https://github.com/DFFurina/RedAPI/forks"><img alt="forks" src="https://img.shields.io/github/forks/DFFurina/RedAPI?style=flat-square&label=forks"></a>
  <a href="https://github.com/DFFurina/RedAPI/issues"><img alt="issues" src="https://img.shields.io/github/issues/DFFurina/RedAPI?style=flat-square&label=issues"></a>
  <a href="https://github.com/DFFurina/RedAPI/commits/main"><img alt="last commit" src="https://img.shields.io/github/last-commit/DFFurina/RedAPI?style=flat-square&label=last%20commit"></a>
  <a href="https://github.com/DFFurina/RedAPI-Library"><img alt="library" src="https://img.shields.io/badge/library-417%20MB-e8543f?style=flat-square&logo=git&logoColor=white"></a>
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/github/license/DFFurina/RedAPI?style=flat-square&label=license"></a>
  <br/>
  <img alt="sources" src="https://img.shields.io/badge/%E6%9D%A5%E6%BA%90-7-2f81f7?style=flat-square">
  <img alt="endpoints" src="https://img.shields.io/badge/%E6%8E%A5%E5%8F%A3-11-3fb950?style=flat-square">
  <img alt="items" src="https://img.shields.io/badge/%E6%9D%A1%E7%9B%AE-18k%2B-3fb950?style=flat-square">
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="rust" src="https://img.shields.io/badge/rust-reqwest%200.11-DEA584?style=flat-square&logo=rust&logoColor=white">
</div>

---

找一张活塞门投影要开五个站，翻页参数三种写法，字段名四套，最后两个还让你登录。**RedAPI 把差异关进 `redapi/adapters/`**，上层只认 `/v1/items`。

当初是为了给 [RTLauncher](https://github.com/cqw-acq/RTLauncher_new) 接投影——每加一个站就得改一次启动器，这么写下去要疯。现在启动器只跟这一层说话。

```bash
git clone https://github.com/DFFurina/RedAPI.git && cd RedAPI
pip install -e .
redapi              # 默认 127.0.0.1:8787
curl -s 'http://127.0.0.1:8787/v1/items?q=活塞门&limit=1'
```

```json
{
  "items": [{
    "uid": "redstonearchive:e597013b-673f-44ea-9cad-d3095b2fea7d",
    "source": "redstonearchive",
    "title": "《与门》",
    "category": "机械与装置",
    "tags": ["活塞门"],
    "dim": { "x": 16, "y": 15, "z": 8 },
    "block_count": 1024,
    "game_version": "1.21.8",
    "author": "xs_xs",
    "download_url": "https://www.redstonearchive.top/api/doors/e597013b-.../file/close"
  }],
  "total": 214, "page": 1, "limit": 1, "has_more": true
}
```

尺寸和方块数是各站自己从文件头里解析出来的，不是估的。

## 接了什么

| id | 站点 | 条目 | 能拿到 |
|:---|:---|:---:|:---|
| `mcschematic` | [MCS 蓝图站](https://www.mcschematic.top/blueprints?acquisition=free) | 4867 | litematic + 材料清单 |
| `mcimg` | [MCIMG](https://mcimg.com/category/1) | 1694 | 帖子附件 |
| `redstonearchive` | [红石档案馆](https://www.redstonearchive.top/gallery) | 214 | nbt，开关双状态 |
| `redenmc` | [RedenMC](https://redenmc.com/zh_cn/litematica) | 1522 | 按尺寸现场生成 |
| `openstmc` | [OpenST](https://openstmc.com/archive) | 94 | 打包 rar |
| `konata` | [刻萌百科](https://www.konata.cn/wiki/category/tools/) | 171 | 教程 Markdown |
| `library` | [投影库](https://github.com/DFFurina/RedAPI-Library) | 10049 | 仓库里的 litematic |

免登录、免费、实时抓。没有 key，不用注册。

## 接口

| 路径 | 干什么 |
|:---|:---|
| `/v1/items` | 列表 / 搜索，不带 `source` 就跨源归并 |
| `/v1/items/{uid}` | 详情 |
| `/v1/items/{uid}/download` | 代下，镜像挂了自动换下一个 |
| `/v1/items/{uid}/preview` | 预览图，`?index=N` |
| `/v1/items/{uid}/source` | 东西在哪，区分能直下和要去网盘点 |
| `/v1/categories` | 分类，`?source=` 可选 |
| `/v1/wiki/articles` | 百科条目，支持 `q` / `category` |
| `/v1/wiki/articles/{id}` | 正文，Markdown 在 `extra.content` |
| `/v1/sources` · `/v1/health` | 能力清单 · 存活状态 |

`uid` 是 `来源:id`，比如 `mcschematic:01a24793-…`、`library:全部的景观树`。

列表参数：`source` `q` `category` `sort` `format` `page` `limit`(≤200)。不适用的会被各源忽略——**MCS 例外，它对未知 query 直接 400**。

跑起来访问 <http://127.0.0.1:8787> 是调用手册，`/docs` 是 OpenAPI。

## 配置

全是环境变量，没有配置文件。

| 变量 | 默认 | 用途 |
|:---|:---|:---|
| `REDAPI_TOKEN` | 空 | 设了就要求 Bearer，对外暴露必须设 |
| `REDAPI_LIBRARY` | 空 | 投影库本地路径，设了不联网 |
| `REDAPI_RATE_PER_MIN` | `240` | 单 IP 每分钟上限 |
| `REDAPI_MAX_DOWNLOAD` | `128M` | 单次代取体积上限 |
| `REDAPI_GH_MIRRORS` | 见 [MIRRORS](docs/MIRRORS.md) | 换镜像顺序 |
| `REDAPI_QUARK_COOKIE` | 空 | 有夸克账号能解开 RedenMC 的直链 |
| `REDAPI_KONATA_DIRECT` | 空 | 设 `1` 让百科走直连 |

## 投影库

10049 个 `.litematic`，13 个分组，417 MB，在另一个仓库：[**RedAPI-Library**](https://github.com/DFFurina/RedAPI-Library)。

不塞主仓库是因为一 clone 就是 400MB，代码仓库没法用了。现在主仓库 0.3MB，库按需要取：

```bash
git clone https://github.com/DFFurina/RedAPI-Library.git   # 全都要
```

只要一个文件的话路径直接拼：

```
https://raw.githubusercontent.com/DFFurina/RedAPI-Library/main/f房屋,建筑大类/xxx.litematic
```

本地 clone 了就把 `REDAPI_LIBRARY` 指过去走磁盘，没有就按镜像链取（`raw` → jsDelivr → 反代，坏的进 5 分钟冷却，实测记录在 [docs/MIRRORS.md](docs/MIRRORS.md)）。

`index.json` 里的尺寸和方块数是手写了个 NBT 读取器从文件头抠的。**标题用文件名**——那批文件的 `Metadata.Name` 里塞的全是上传者的引流文案，上百字，没法当标题；原文在 `meta_title` 里留着。

## Rust

`rust/redapi` 是独立 crate，`reqwest 0.11` + `rustls`，跟 RTLauncher 的 `src-tauri` 版本对齐。

```toml
redapi = { path = "vendor/redapi" }
```

```rust
let c = redapi::Client::local()?;
let p = c.items(&redapi::ItemQuery::new().q("世吞").limit(10)).await?;

for it in &p.items {
    println!("{} {:?}", it.title, it.dim);
}

c.download_with_progress(&it.uid(), "dl/a.litematic", |p| {
    println!("{:.0}%", p.ratio() * 100.0);
}).await?;
```

有的条目下不了（在网盘上），先问一句：

```rust
let loc = c.source(&it.uid()).await?;
if loc.needs_browser() { open_url(&loc.url) } else { c.download_to(&it.uid(), path).await?; }
```

Tauri command 的写法和错误处理在 [docs/RUST.md](docs/RUST.md)。

## 坑

> [!WARNING]
> **RedenMC 的成品在夸克网盘。** 接口 302 过去匿名下不了（`401 require login`，客人只放单张图片）。所以它的 `/download` 会给 502，`/source` 返回 `kind=pan` 加分享链接，交给系统浏览器。有夸克账号就设 `REDAPI_QUARK_COOKIE`。

> [!NOTE]
> **RedenMC 还是生成器不是仓库。** 投影按 `xSize`/`zSize` 现场算，条件只有 `max()` `min()` `mod()` 三种。适配器挑了个合法尺寸放在 `extra.generated_size`，改 `download_url` 的 query 就能换。

- **刻萌百科对本机 IP 直接 RST**，不是 403 是连接重置。默认走 `r.jina.ai` 读 Markdown，免费额度有限，别刷。
- **OpenST 会 429**，归档页读一次缓存在进程里。它的 CDN 还挑 UA，非浏览器 UA 直接拒——适配器统一用浏览器 UA。
- **跨源归并按 `created_at` 倒序**，各站时间格式不统一，只看个大概。要准就指定 `source`。
- 预览图各站格式不同，MCS 是 webp，MCIMG 是 png。

## 安全

默认按"跑在本机给启动器用"配的：只听 `127.0.0.1`，出站域名白名单 + DNS 查内网（SSRF），代取有体积上限，静态路径钉在该目录里，单 IP 限流 240/分钟，响应头带 `nosniff` / `no-referrer` / `X-Frame-Options: DENY`。

**对外开之前先设 `REDAPI_TOKEN` 再套反代**，别直接把 8787 扔公网。

细节在 [docs/API.md](docs/API.md)。

## 许可

MIT。抓来的数据和投影版权归各站与原作者，这里只做接口聚合。

投影库里那些文件的作者在文件名里写了好几遍「纯免费分享，付费购买请退款并举报」，尊重一下。
