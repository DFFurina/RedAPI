<div align="center">
  <img src="assets/logo.png" width="160" />
  <h1>RedAPI</h1>
  <p>投影站的聚合接口，七个来源一套字段</p>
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

给 [RTLauncher](https://github.com/cqw-acq/RTLauncher_new) 接投影站，接到第二个就不想接了。MCS 把结果放 `items`，MCIMG 放 `rows`，红石档案馆放 `doors`，RedenMC 放 `d`，翻页一个叫 `page` 一个叫 `pageNum`，RedenMC 还得带 `lang`。每接一个站就在启动器里加一套解析，纯体力活。

后来就把这层拆出来单独跑了。站点怎么翻页、怎么拼 URL、下载走哪条链路，全塞进 `redapi/adapters/`，外面只剩一个 `/v1/items`。

```bash
git clone https://github.com/DFFurina/RedAPI.git && cd RedAPI
pip install -e .
redapi
```

问一句活塞门：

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

`dim` 和 `block_count` 不是我算的，是各站自己解 litematic 头解出来的，MCS 那份还给到材料清单。没有这个字段的源就填 `null`。

## 接了哪些

| id | 站点 | 条目 | 下载 |
|:---|:---|:---:|:---|
| `mcschematic` | [MCS 蓝图站](https://www.mcschematic.top/blueprints?acquisition=free) | 4867 | 直链 |
| `mcimg` | [MCIMG](https://mcimg.com/category/1) | 1694 | 帖子附件 |
| `redstonearchive` | [红石档案馆](https://www.redstonearchive.top/gallery) | 214 | nbt，开关两份 |
| `redenmc` | [RedenMC](https://redenmc.com/zh_cn/litematica) | 1522 | 现场生成，落在网盘 |
| `openstmc` | [OpenST](https://openstmc.com/archive) | 94 | rar |
| `konata` | [刻萌百科](https://www.konata.cn/wiki/category/tools/) | 171 | 只有教程，没投影 |
| `library` | [投影库](https://github.com/DFFurina/RedAPI-Library) | 10049 | 仓库文件 |

都是免登录扒的，跑的时候不用 key。

## 接口

`/v1/items` 列表和搜索，`/v1/items/{uid}` 详情，后面接 `/download` `/preview` `/source` 分别是拿文件、拿预览图、问这东西原始在哪。另外还有 `/v1/categories`、`/v1/wiki/articles`、`/v1/wiki/categories`、`/v1/sources`、`/v1/health`。

夸克那边单开了一组 `/v1/quark/*`：`list` 列目录、`parse` 换直链、`redirect` 直接 302、`fetch` 代下、`clean` 清转存。跟 items 分开是因为它跟"投影条目"没关系，任何夸克分享都能丢进去。

`uid` 写成 `来源:id`，比如 `mcschematic:01a24793-…`。裸 id 也认，会挨个源试一遍，慢。

列表参数 `source` `q` `category` `sort` `format` `page` `limit`，limit 上限 200。不认识的参数各源会忽略，MCS 除外，它直接 400。

跑起来 `/` 是调用手册，`/docs` 是 OpenAPI。

## 撞上的事

夸克那个"10049 文件"其实只是一个文件，388MB 的 exe。我一开始以为是 10049 个分开的，还在琢磨怎么抓目录，后来把头部两兆拉下来 grep 签名，在偏移 444416 看到 `Rar!`，才知道是 WinRAR 自解压包。解包又是另一个坑，Windows 自带的 bsdtar 不认 RAR5，报 `Unrecognized archive format`，本机也没装 7-Zip，最后翻到 PeaZip 目录里捎带了个 `7z.exe` 才打开。

下载也磨人。夸克单连接给我限到 30KB/s，388MB 按这速度得四个小时，切成 2MB 的块开 32 路并发才到 1.2MB/s，脚本留在 `scripts/pan_quark.py`。

MCS 那边是白名单校验，`pageSize` 直接 400，得叫 `limit`。参数名是把 Nuxt 那堆 bundle 全下下来 grep 出来的。

OpenST 卡我最久。一直 502，我以为是限流，查了半天发现是 UA，它看见 `RedAPI/1.0` 就 429，换成浏览器 UA 好了。换完还是 502，因为它 302 到 `cdn.openstmc.com`，那域名我白名单里没写，被自己的 SSRF 挡了一次。

jsDelivr 还有个 20MB 的单文件上限，库里最大那个 31MB，所以镜像顺序不能把它排第一。

建索引第一次卡在 9500，自己的 NBT 读取器遇到长度过 4096 的列表跳错了位置，后面全在解垃圾数据，加了个 `skip_payload` 只挪指针才跑完。

## 投影库

10049 个 litematic，417MB，扔另一个仓库了：[RedAPI-Library](https://github.com/DFFurina/RedAPI-Library)。

本来在主仓库里，clone 一次 400MB，我自己都不想 clone 第二遍。现在主仓库 0.3MB，库单独取。本机 clone 了就把 `REDAPI_LIBRARY` 指过去，走磁盘，没 clone 就按镜像链取，`raw` → jsDelivr → 反代，坏掉的镜像冷却五分钟。哪些镜像还活着我挨个测过，记在 [docs/MIRRORS.md](docs/MIRRORS.md)。

那批文件的 `Metadata.Name` 里全是上传者的引流文案，一百多字，还夹着"闲鱼购买请退款"。当标题没法看，只能退回文件名，原文塞进 `meta_title` 留着。

## Rust

`rust/redapi` 是独立 crate，`reqwest 0.11` + `rustls`。卡 0.11 是因为 RTLauncher 的 `src-tauri` 用的就是这版，不想为了个客户端把整个启动器升上去。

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

## 没弄好的

RedenMC 的成品它自己扔夸克网盘，接口 302 过去，匿名拿不到。我原以为找对参数就行，试了两小时发现不是——夸克游客只放图片，同一个分享里 jpg 能给直链，litematic 就 `require login`，跟文件大小无关。

所以 items 这边的 `/download` 对它只会 502，`/source` 给 `kind=pan` 加分享链接。真要下东西走 `/v1/quark/parse`，配了 `REDAPI_QUARK_COOKIE` 就能换出直链。证据和链路在 [docs/API.md](docs/API.md)。

跨源归并按 `created_at` 倒序，各站时间格式不统一，有的带时区有的不带，只是让结果别太难看。

预览图没统一，MCS 是 webp，MCIMG 是 png，直接透传。

刻萌百科拿的是 `r.jina.ai` 转出来的 Markdown，不是原始 HTML，偶尔丢表结构。

配置都是环境变量。`REDAPI_TOKEN` 对外开必须设，不设就只听 127.0.0.1；`REDAPI_LIBRARY` 指本地投影库；`REDAPI_MAX_DOWNLOAD` 单次代取上限默认 128M；`REDAPI_RATE_PER_MIN` 默认 240。剩下的在 [docs/API.md](docs/API.md)。

## 许可

MIT。

数据和投影版权归各站和原作者。投影库那些文件的原作者在文件名里写了好几遍"纯免费分享，付费购买请退款并举报"，别拿去卖。
