# RedAPI

红石与投影社区的大一统接口。一个 HTTP 服务把六个来源的投影/教程数据收成同一套数据结构，外加一个跟着仓库走的本地投影库。

**为什么要它**：各个站点字段名、分页方式、下载链路全不一样。RTLauncher 里每接一个站就要写一遍解析，加一个站改一次代码。RedAPI 把这些差异收在适配器里，上层只认 `/v1/items`。

## 主要内容

| 来源 | 站点 | 条目 | 下载 |
|------|------|------|------|
| `mcschematic` | [MCS 蓝图站](https://www.mcschematic.top/blueprints?acquisition=free) | 4864 | 直链 litematic |
| `mcimg` | [MCIMG](https://mcimg.com/category/1) | 1694 | `/profile/upload/` 直链 |
| `redstonearchive` | [红石档案馆](https://www.redstonearchive.top/gallery) | 214 | `/api/doors/{id}/file/{kind}` |
| `redenmc` | [RedenMC](https://redenmc.com/zh_cn/litematica) | 1522 | 按 xSize/zSize 现场生成 |
| `openstmc` | [OpenST](https://openstmc.com/archive) | 94 | `/api/download?id=` |
| `konata` | [刻萌百科](https://www.konata.cn/wiki/category/tools/) | 100+ | 教程正文（Markdown） |
| `library` | 本仓库 `library/` | 10049 | 仓库内文件 |

全部免登录、免费、实时抓取。没有 key，没有代理池，不需要注册。

`library/` 是 B 站 BV1AkkwBDEwf 那个「投影文件完整版」合集的归档，10049 个 `.litematic`，约 417 MB。原始分享在夸克/百度网盘，要登录才能下，这里放一份可以直接 clone 的。

## 环境要求

- Python >= 3.10
- Rust >= 1.77（只有用 Rust 客户端才需要）
- 装依赖：`pip install -e .`

## 安装与运行

```bash
pip install -e .
redapi --port 8787
```

或者直接：

```bash
uvicorn redapi.server:app --port 8787 --reload
```

起来之后 `http://127.0.0.1:8787/docs` 是自动生成的 OpenAPI 文档，可以直接在页面上点。

## 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/v1/health` | 存活与已注册来源 |
| GET | `/v1/sources` | 各来源能力清单 |
| GET | `/v1/items` | 列表/搜索，不带 `source` 时跨源归并 |
| GET | `/v1/items/{uid}` | 详情，`uid` 形如 `mcschematic:01a24793-...` |
| GET | `/v1/items/{uid}/download` | 代理下载，流式透传上游文件 |
| GET | `/v1/items/{uid}/preview` | 代理预览图 |
| GET | `/v1/items/{uid}/source` | 内容原始位置，`kind=pan` 表示在网盘上要人点 |
| GET | `/v1/categories` | 分类，可带 `source` |
| GET | `/v1/wiki/articles` | 刻萌百科条目 |
| GET | `/v1/wiki/articles/{id}` | 条目正文（Markdown） |
| GET | `/v1/wiki/categories` | 百科分类 |
| GET | `/library/*` | 静态取 `library/` 里的文件 |

`/v1/items` 的参数：

- `source` — `mcschematic` / `mcimg` / `redstonearchive` / `redenmc` / `openstmc` / `library`
- `q` — 关键词
- `category` — 分类 slug 或 id，各站自己的
- `sort` — `latest` / `oldest` / `popular` / `least_popular` / `featured`，不适用的源会忽略
- `format` — `litematic` / `schem` / `nbt` / `rar`
- `page` / `limit` — `limit` 上限 200

```bash
curl 'http://127.0.0.1:8787/v1/items?q=活塞门&limit=5'
curl 'http://127.0.0.1:8787/v1/items?source=library&category=h红石机械,功能性建筑等&limit=3'
curl -OJ 'http://127.0.0.1:8787/v1/items/library:某投影/download'
```

返回的条目字段是固定的，缺就是 `null`：

```
id uid source title description category category_id tags cover_url preview_urls
author author_url page_url download_url file_format file_size dim{x,y,z}
block_count game_version license stats{views,downloads,likes,favourites}
created_at updated_at extra
```

## Rust 接入

见 [docs/RUST.md](docs/RUST.md)。客户端在 `rust/redapi`，依赖 `reqwest 0.11` + `tokio`，和 RTLauncher 的 `src-tauri` 对得上。

```rust
let c = redapi::Client::local()?;
let p = c.items(&redapi::ItemQuery::new().q("世吞").limit(10)).await?;
for it in &p.items {
    c.download_to(&it.uid(), format!("./dl/{}.litematic", it.id)).await?;
}
```

## 本地投影库

`library/` 是 13 个分类的 10049 个 `.litematic`，`library/index.json` 是索引（含尺寸、方块数、sha1，从 NBT 头里读出来的）。

```bash
python scripts/build_index.py --root library
```

改完文件重跑一次就行。

## 已知问题

- **RedenMC 不是文件仓库**。它的投影由服务端按 `xSize`/`zSize` 现场生成，同一个 key 取不同尺寸是两个不同的东西。适配器按条目里的 `conditions`（`max()/min()/mod()`）挑了一个合法尺寸填进 `extra.generated_size`，想换尺寸直接改 `download_url` 的 query。
- **RedenMC 的成品放在夸克网盘**，接口 302 过去之后要登录才能下（`401 require login`，客人只放单个图片）。所以它的 `/download` 默认会 404 并带上分享链接，`/source` 会返回 `kind=pan` + 分享页地址，让启动器给个「打开网盘」的按钮。有夸克账号的话设 `REDAPI_QUARK_COOKIE`，解析器会带上 Cookie 把直链换出来。
- **OpenST 限流**。连续请求会 429，适配器把归档页读一次缓存在进程里，翻页不再回源。进程重启才重新拉。
- **刻萌百科直连不通**。站点对本机 IP 直接 RST，默认走 `r.jina.ai` 读 Markdown。哪天直连能通，设 `REDAPI_KONATA_DIRECT=1` 就切回去。jina 免费额度有限，别拿它刷。
- **MCS 蓝图站参数校验严格**，多传一个没见过的 query 就 400。适配器里是白名单，加新参数记得同步。
- **夸克网盘的直链会过期**。`scripts/pan_quark.py` 每次跑都会重新解析，别缓存链接。
- 预览图是上游转发的，MCS 那边是 webp，MCIMG 是 png，没有统一格式。
- 跨源归并（不带 `source`）按 `created_at` 倒序排，各站时间格式不完全一致，只用来看个大概。

## 致谢

- [MCS 蓝图站](https://www.mcschematic.top/) —— 公开了一套 `/api/v1`，字段给得很足
- [MCIMG](https://mcimg.com/) —— 附件直链没设防
- [红石档案馆](https://www.redstonearchive.top/) —— nbt 结构文件开放下载
- [RedenMC](https://redenmc.com/) —— zly2006 的投影生成器
- [OpenST](https://openstmc.com/) —— 开源生电库
- [刻萌百科](https://www.konata.cn/wiki/) —— 写得最认真的中文生电教程之一
- [RTLauncher](https://github.com/cqw-acq/RTLauncher_new) —— 这套接口一开始就是给它写的
- 投影合集来源：[BV1AkkwBDEwf](https://www.bilibili.com/video/BV1AkkwBDEwf/)

## 许可

MIT。抓来的数据版权归各站和原作者，本仓库只做接口聚合；`library/` 里的投影同样归原作者，别拿去商用。
