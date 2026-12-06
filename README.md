<div align="center">
  <img src="assets/logo.png" width="160" />
  <h1>RedAPI</h1>
  <p>投影站的聚合接口。七个来源，一套字段。</p>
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

给 [RTLauncher](https://github.com/cqw-acq/RTLauncher_new) 接投影站的时候，第二个站就不想干了。MCS 把结果放 `items`，MCIMG 放 `rows`，红石档案馆放 `doors`，RedenMC 放 `d`；翻页一个叫 `page` 一个叫 `pageNum`，RedenMC 还得带 `lang`。每接一个站都要在启动器里加一套解析。

后来干脆拆出一层服务。站点怎么翻页、怎么拼 URL、下载走哪条链路，全关在 `redapi/adapters/`；启动器只管说"我要活塞门的投影"，拿回来的都是同一套结构。

```bash
git clone https://github.com/DFFurina/RedAPI.git && cd RedAPI
pip install -e .
redapi
```

然后：

```bash
curl 'http://127.0.0.1:8787/v1/items?q=活塞门&limit=1'
```

```json
{
  "items": [{
    "uid": "redstonearchive:e597013b-673f-44ea-9cad-d3095b2fea7d",
    "title": "《与门》",
    "category": "机械与装置",
    "tags": ["活塞门"],
    "dim": { "x": 16, "y": 15, "z": 8 },
    "block_count": 1024,
    "game_version": "1.21.8",
    "author": "xs_xs",
    "download_url": "https://www.redstonearchive.top/api/doors/e597013b-.../file/close"
  }],
  "total": 214
}
```

尺寸和方块数不是我算的，是各站自己从 litematic 头里解析出来的，MCS 那份还给到材料清单。没这个字段的源就填 `null`。

## 现在接了这些

| id | 站点 | 条目 | 下载 |
|:---|:---|:---:|:---|
| `mcschematic` | [MCS 蓝图站](https://www.mcschematic.top/blueprints?acquisition=free) | 4867 | 直链 |
| `mcimg` | [MCIMG](https://mcimg.com/category/1) | 1694 | 帖子附件 |
| `redstonearchive` | [红石档案馆](https://www.redstonearchive.top/gallery) | 214 | nbt，开关两份 |
| `redenmc` | [RedenMC](https://redenmc.com/zh_cn/litematica) | 1522 | 现场生成，落在网盘 |
| `openstmc` | [OpenST](https://openstmc.com/archive) | 94 | rar |
| `konata` | [刻萌百科](https://www.konata.cn/wiki/category/tools/) | 171 | 只有教程，没投影 |
| `library` | [投影库](https://github.com/DFFurina/RedAPI-Library) | 10049 | 仓库文件 |

全都是免登录扒下来的。跑的时候不需要 key。

## 接口

`/v1/items` 列表和搜索，`/v1/items/{uid}` 详情，后面加 `/download` `/preview` `/source` 拿文件、预览图、原始位置。
还有 `/v1/categories`、`/v1/wiki/articles`、`/v1/wiki/categories`、`/v1/sources`、`/v1/health`。

`uid` 是 `来源:id`。裸 id 也认，会挨个源试一遍，慢。

列表参数 `source` `q` `category` `sort` `format` `page` `limit`（上限 200）。不认识的参数各源会忽略，MCS 除外，它直接 400。

服务跑起来后 `/` 是调用手册页，`/docs` 是 OpenAPI。

## 做的时候撞上的事

这些是真花了时间的，写下来省得下次再踩：

**夸克那个"10049 文件"不是 10049 个文件。** 分享里只有一个 388MB 的 exe。我把头部 2MB 拉下来搜签名，在偏移 444416 找到 `Rar!`，才知道是 WinRAR 自解压包。

**Windows 自带的 bsdtar 读不了 RAR5**，报 `Unrecognized archive format`。本机没装 7-Zip，最后用的是 PeaZip 目录里捎带的那个 `7z.exe`（26.04，认 RAR5）。

**夸克单连接限到 30KB/s。** 388MB 按这个速度要四个小时，切成 2MB 的块开 32 路并发才到 1.2MB/s。脚本还在 `scripts/pan_quark.py`。

**MCS 的参数校验是白名单的**，`pageSize` 直接 400，得叫 `limit`。我是把 Nuxt 的 bundle 全下下来 grep 出来的参数名。

**OpenST 的 CDN 挑 UA**，`RedAPI/1.0` 给我 429，换浏览器 UA 就正常。为这个排查了半天 502。它还会 302 到 `cdn.openstmc.com`，我自己的 SSRF 白名单又拦了一次。

**jsDelivr 单文件限 20MB。** 库里最大的投影 31MB，所以镜像顺序不能把它排第一。

**那批投影的 `Metadata.Name` 全是上传者的引流文案**，一百多字，还夹着"闲鱼购买请退款"。标题只能退回文件名，原文塞进 `meta_title` 留着。

**第一次建索引卡在 9500。** 自己的 NBT 读取器遇到长度超过 4096 的列表就跳错了位置，后面全在解垃圾数据。加了个 `skip_payload` 只挪指针才跑完。

## 投影库

10049 个 litematic，417MB，放另一个仓库：[RedAPI-Library](https://github.com/DFFurina/RedAPI-Library)。

一开始是放在主仓库的，clone 一次 400MB，我自己都不想 clone 第二遍。现在主仓库 0.3MB，库单独取。

本机 clone 了就把 `REDAPI_LIBRARY` 指过去走磁盘。没有的话按镜像链取，`raw` → jsDelivr → 反代，坏的镜像冷却五分钟。哪些镜像还活着我实测过，写在 [docs/MIRRORS.md](docs/MIRRORS.md)。

## Rust

`rust/redapi` 是独立 crate，`reqwest 0.11` + `rustls`。选 0.11 是因为 RTLauncher 的 `src-tauri` 用的就是这版，不想为了个客户端把整个启动器的 reqwest 升上去。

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

## 配置

全是环境变量。`REDAPI_TOKEN` 对外开必须设，不设就只监听 127.0.0.1。`REDAPI_LIBRARY` 指向本地投影库。`REDAPI_MAX_DOWNLOAD` 是单次代取上限，默认 128M。`REDAPI_RATE_PER_MIN` 默认 240。镜像顺序用 `REDAPI_GH_MIRRORS` 改。剩下的在 [docs/API.md](docs/API.md)。

## 还没弄好的

RedenMC 的成品它自己放在夸克网盘里，接口 302 过去，匿名拿不到（`401 require login`）。我能做的只有 `/source` 返回 `kind=pan` 加分享链接，让人自己开浏览器。设了 `REDAPI_QUARK_COOKIE` 能解开，但那得有账号。

跨源归并按 `created_at` 倒序，各站时间格式不统一，有的带时区有的不带。只是为了结果别太难看。

预览图没统一，MCS 是 webp，MCIMG 是 png，直接透传。

刻萌百科拿的是 `r.jina.ai` 转出来的 Markdown，不是原始 HTML，偶尔会丢表结构。

## 许可

MIT。

抓来的数据和投影版权归各站和原作者。投影库那些文件的原作者在文件名里写了好几遍"纯免费分享，付费购买请退款并举报"，别拿去卖。
