# RedAPI 接口细节

`/docs` 有自动生成的 OpenAPI，这里只写文档里看不出来的东西：上游怎么翻页、哪些字段是补的、下载链路怎么走。

## uid 规则

`{source}:{id}`。冒号后面是上游自己的 id 原样保留，不再加工。

| 来源 | id 形态 | 例子 |
|------|---------|------|
| mcschematic | UUIDv7 | `mcschematic:01a24793-e801-7010-b7d0-ba9233a70368` |
| mcimg | postId 数字 | `mcimg:12852` |
| redstonearchive | UUIDv4 | `redstonearchive:e597013b-673f-44ea-9cad-d3095b2fea7d` |
| redenmc | key 字符串 | `redenmc:yisibite-world-eater-v4` |
| openstmc | sub_id | `openstmc:sub-1782403150143` |
| library | 文件名去扩展 | `library:MC原版总统山` |

`library` 的 id 如果撞名（同文件名不同目录），后面的加 `~2`、`~3`，规则在 `scripts/build_index.py` 里。

`/v1/items/{uid}` 也接受裸 id，不带前缀时会挨个源试一遍，慢，能带就带。

### library 两种模式

投影库单独放在 `DFFurina/RedAPI-Library`，主仓库里没有这些文件。适配器有两种跑法：

- **本地**：设 `REDAPI_LIBRARY` 指向 clone 下来的目录，`index.json` 和投影文件都读盘；
- **远端**：没设就按镜像顺序去取 `index.json`，缓存到 `~/.cache/redapi/library-index.json`（TTL 一天），
  下载时再逐个镜像试具体文件。镜像清单和冷却逻辑在 `redapi/gh.py`，实测记录见 [MIRRORS.md](MIRRORS.md)。

远端模式下 `/v1/items/library:X/download` 会依次试 `raw` → `jsdelivr` → `gh-proxy` → `ghfast`，
前面挂了自动换下一个，全挂才报 502。`/v1/health` 里的 `library` 字段会告诉你当前是哪种模式。

## 各源实录

### mcschematic — `https://www.mcschematic.top/api/v1`

最正规的一个。列表：

```
GET /api/v1/blueprints?page=1&limit=24&q=&category=&sort=&format=&contentTag=&mod=&gameVersion=
```

`limit` 上限 60；`sort` 取 `latest|oldest|popular|least_popular|featured`；`gameVersion` 用 family 形式（`java-1.21`，不是 `1.21`）。

**参数校验是白名单式的**，多传一个它不认识的 query 直接 `400 INVALID_REQUEST`。比如 `acquisition=free` 网页上有、接口不认。加参数前先试。

响应 `{items[], totalCount, page, pageSize, totalPages}`。

详情 `/api/v1/blueprints/{id}` 里多了 `trustedAnalysis`，是站点自己解析 litematic 得到的：`dimensions{x,y,z}`、`sourceBlockCount`、`paletteSize`、`materials[{blockId,count}]`。这些是白捡的，直接塞进 `extra.materials`。

下载 `/api/v1/blueprints/{id}/versions/{n}/download`，`Content-Type: application/octet-stream`，body 是 gzip 的 litematic，不校验登录。

其它：`/api/v1/categories`（86 个）、`/api/v1/creators`、`/api/v1/site-capabilities`。

### mcimg — `https://mcimg.com/shimu/api/forum`

若依（RuoYi）论坛那套。列表：

```
GET /shimu/api/forum/post/list?pageNum=1&pageSize=20&categoryId=&keyword=&orderByColumn=hotScore&isAsc=desc
```

响应是 `{total, code, msg, rows[]}`，注意是 `rows` 不是 `items`。

详情 `GET /shimu/api/forum/post/{postId}`，返回 `{data:{...}}`。

**附件在正文 HTML 里**，长这样：

```html
<div class="re-file" data-name="星茶会.litematic" data-size="2117"
     data-url="/profile/upload/2026/12/06/星茶会_20261206062002A051.litematic">
```

适配器用正则把 `re-file` 节点整个抠出来，取 `data-url` 补成绝对地址。正文里没有附件节点时退一步找裸的 `/profile/upload/*.litematic` 链接。一个帖子可以挂多个附件，全在 `extra.files` 里。

分类 `/shimu/api/forum/category/list`，是个两层树，`parentId=0` 是根。

### redstonearchive — `https://www.redstonearchive.top/api`

```
GET /api/doors?page=1&per_page=24&category=&sort=&edition=&q=
```

`sort` 取 `latest|downloads|likes|favorites|views`；`edition` 是 `java`/`bedrock`；`category` 是 `me|di|mo|sd|gm|cs`（机械、数字电路、移动机械、存储物流、游戏机制、客户端）。

响应 `{doors[], page, per_page, has_more, total}`。条目里 `size` 是 `[x,y,z]` 数组，`files` 是可用文件类型列表（`close`/`open`/`preview`/`bundle`），`file_formats` 是类型到格式的映射。门类作品有开/关两个状态，所以两个文件。

下载 `GET /api/doors/{id}/file/{kind}`，直接回 `application/octet-stream`。

它没有分类接口，`/api/categories` 是 404。分类计数藏在 `/api/stats` 里，适配器拿那个拼。

`file` 响应头里带的 `filename="structure"` 没扩展名，另一个 `filename*=UTF-8''...` 才是真名。适配器优先取后者。

### redenmc — `https://redenmc.com/api/mc-services`

这个跟别的不一样：**它不是文件仓库，是生成器**。

```
GET /api/mc-services/yisibite/?lang=zh_cn&page=1&pageSize=18&order=downloads
```

`order` 取 `downloads|createdAt|random-extra|upVotes`。响应 `{d[], count, downloads}`。

条目里最关键的是 `conditions`：

```json
{"x": ["max(2006)", "mod(6,0)", "min(30)"], "y": [], "z": ["max(2006)", "min(80)"]}
```

意思是这个投影的 x 长度必须满足「不超过 2006、6 的倍数、不小于 30」。真实下载是：

```
GET /api/mc-services/yisibite/{key}?xSize=126&zSize=126
```

回 `302` 到生成的 `.litematic`。不带 `xSize` 就是 `{"error":"Missing xSize"}`。

**302 指向的是夸克网盘分享页**（`https://pan.quark.cn/s/xxxx`），不是文件。分享页匿名请求会被 Quark 挡：

```
POST /1/clouddrive/file/download  ->  401 require login [pc web guest only allows single image]
```

所以 `download` 这条路默认走不通，会返回 404 并明确写出分享地址。`/source` 端点会老老实实给出 `kind=pan` 和那个链接。设了 `REDAPI_QUARK_COOKIE` 之后解析器能换出直链，`download` 就通了。

适配器按 `conditions` 算了一个合法值填进 `extra.generated_size`，想改尺寸直接改 `download_url` 的 query 就行，别绕。条件只有 `max(N)` / `min(N)` / `mod(M,R)` 三种写法，`_pick_size` 从较小值往上试，第一个同时满足全部条件的就用。

搜索走另一条：`/api/mc-services/litematica/search?q=&lang=zh_cn&page=&pageSize=`。

标签 `/api/mc-services/tags`，318 个，`type` 分 `Category` 和 `Feature`。

### openstmc — `https://openstmc.com`

SPA，没有列表接口。归档页 `/archive` 是 SSR 的，全部数据塞在一个 script 里：

```html
<script id="vike_pageContext" type="application/json">{...}</script>
```

`data.items` 是数组，94 条，字段 `id name author tags description category preview display thumb filename sub_id`。

下载 `GET /api/download?id={sub_id}`，预览 `/content/{分类路径}/thumb.webp`。

站点对连续请求 429，适配器把这份 JSON 读一次缓存在进程里，之后翻页/搜索都在内存里做。

### konata — `https://www.konata.cn/wiki`

站点直接连会 RST（握手中断，不是 403）。默认走 `https://r.jina.ai/{原 url}` 拿 Markdown，`REDAPI_KONATA_DIRECT=1` 可以切回直连。

百科首页 + 6 个分类页里有全部条目的链接和摘要，适配器把它们拼成一张表缓存起来；取正文时再按 slug 单独拉一页，原样把 Markdown 放进 `extra.content`，`extra.sections` 是正文里的二级标题。

`type=wiki` 的条目没有 `download_url`，它是文档不是投影。

## 代理下载

`/v1/items/{uid}/download` 不在本地缓存，每次回源，把上游的 `Content-Type` 和 body 原样透传，只补一个 `Content-Disposition` 和 `X-RedAPI-Source`。

下载链路会先问适配器要**候选地址列表**（`download_candidates`），逐个试：`library` 远端模式会给出全部镜像，
前一个失败就换下一个；其它源只有一个。

代取有体积上限（默认 128 MB），超了直接断开——上游突然返回一个大文件不会把内存吃光。

`Content-Disposition` 里的文件名优先用上游给的，上游给的不带扩展名就按内容头补（`Rar!` → `.rar`，`PK` → `.zip`，gzip 的按适配器声明的格式走）。非 ASCII 文件名走 RFC5987 的 `filename*`，`filename="..."` 那个位置只放 ASCII 兜底。

上游 4xx/5xx 时会变成 `502`，body 里带每个候选的失败原因，方便排查。

## 安全边界

- 出站只允许 `security._ALLOWED_HOSTS` 里的域名（上游站点 + 镜像 + 夸克），且解析结果不能落在内网网段；
- `file://` 只在 `library` 本地模式下由适配器自己产生，且要过 `safe_path` 的前缀校验；
- `/library/*` 静态路由只在设了 `REDAPI_LIBRARY` 且目录存在时挂载；
- 限流按客户端 IP，默认 240 次/分钟；
- 设了 `REDAPI_TOKEN` 后所有 `/v1/*` 要 Bearer。

## /source

`/v1/items/{uid}/source` 回答「这东西到底在哪」：

```json
{"uid": "redenmc:loopbreakerl1-5", "source": "redenmc", "kind": "pan",
 "url": "https://pan.quark.cn/s/05746cdf208c"}
```

`kind=file` 时 `url` 可以 `open` 出去；`kind=pan` 是网盘分享页，必须人在浏览器里点下载，客户端该做的是弹个按钮把 `url` 交给系统浏览器（Tauri 里 `tauri_plugin_opener`）。

## 跨源归并

`/v1/items` 不带 `source` 时并发打所有声明了 `list` 的适配器，每个源给 `limit` 条，合起来按 `created_at` 倒序取前 `limit` 条，`total` 是各源 total 相加。

这个排序不精确：各站时间格式不统一（有的是 ISO8601 带 Z，有的没时区，`redenmc` 干脆给毫秒时间戳字符串），只是让结果别太难看。要准就指定 `source`。

`page` 在跨源模式下对每个源都生效，所以第 2 页是「每个源的第 2 页」，不是全局第 2 页。
