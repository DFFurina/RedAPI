# 各站接口实录

`/docs` 里有 OpenAPI，能看参数不能看坑。这里记的是抓的时候摸出来的东西，哪个参数不能多传、哪个字段是白捡的、下载到底跳到哪去。

## uid

统一 `来源:id`，冒号后面是人家自己的 id，不改。

| 来源 | id 长什么样 | 例子 |
|:---|:---|:---|
| mcschematic | UUIDv7 | `mcschematic:01a24793-e801-...` |
| mcimg | postId | `mcimg:12852` |
| redstonearchive | UUIDv4 | `redstonearchive:e597013b-...` |
| redenmc | key 字符串 | `redenmc:yisibite-world-eater-v4` |
| openstmc | sub_id | `openstmc:sub-1782403150143` |
| library | 文件名去扩展名 | `library:MC版 总统山` |

`library` 撞名的话后面的加 `~2`、`~3`，规则在 `scripts/build_index.py` 里。

`/v1/items/{uid}` 也吃裸 id，不带前缀时会挨个源试，慢，能带就带。

## mcschematic

`https://www.mcschematic.top/api/v1`，最正规的一个。

```
GET /api/v1/blueprints?page=1&limit=24&q=&category=&sort=&format=&contentTag=&mod=&gameVersion=
```

`limit` 最大 60。`sort` 取 `latest` `oldest` `popular` `least_popular` `featured`。`gameVersion` 得写 family 那种，`java-1.21` 行，`1.21.1` 不行，会 400。

**它对参数是白名单校验的**，多塞一个它没见过的 query 就 `400 INVALID_REQUEST`。网页上那个 `?acquisition=free` 接口根本不认，别照抄。加参数前先试。

返回 `{items[], totalCount, page, pageSize, totalPages}`。

详情 `/api/v1/blueprints/{id}` 里多一个 `trustedAnalysis`，是站点自己解 litematic 得到的：`dimensions`、`sourceBlockCount`、`paletteSize`、`materials[{blockId,count}]`。这些白捡，直接塞进 `extra.materials`。

下载 `/api/v1/blueprints/{id}/versions/{n}/download`，直接回 gzip 的 litematic，不查登录。

另外 `/api/v1/categories`（86 个）、`/api/v1/creators`、`/api/v1/site-capabilities` 都能直接打。

## mcimg

`https://mcimg.com/shimu/api/forum`，若依那套。

```
GET /shimu/api/forum/post/list?pageNum=1&pageSize=20&categoryId=&keyword=&orderByColumn=hotScore&isAsc=desc
```

返回 `{total, code, msg, rows[]}`，是 `rows` 不是 `items`。详情 `GET /shimu/api/forum/post/{postId}`，外面再包一层 `{data:{...}}`。

**附件在正文 HTML 里**，长这样：

```html
<div class="re-file" data-name="星茶会.litematic" data-size="2117"
     data-url="/profile/upload/2026/12/06/星茶会_20261206062002A051.litematic">
```

正则把 `re-file` 整个节点抠出来取 `data-url`，补成绝对地址就行。没这个节点的帖子，退一步找裸的 `/profile/upload/*.litematic`。一个帖子能挂好几个附件，全放 `extra.files`。

分类 `/shimu/api/forum/category/list` 是两层的树，`parentId=0` 是根。

## redstonearchive

`https://www.redstonearchive.top/api`。

```
GET /api/doors?page=1&per_page=24&category=&sort=&edition=&q=
```

`sort` 取 `latest` `downloads` `likes` `favorites` `views`，`edition` 是 `java` / `bedrock`，`category` 是 `me` `di` `mo` `sd` `gm` `cs`（机械、数字电路、移动机械、存储物流、游戏机制、客户端）。

返回 `{doors[], page, per_page, has_more, total}`。条目里 `size` 是 `[x,y,z]` 数组，`files` 列出有几个文件（门类有开、关两份，还有 bundle），`file_formats` 是类型到后缀的映射。

下载 `/api/doors/{id}/file/{kind}`，回二进制。**响应头里有两个文件名**，`filename="structure"` 那个没后缀，真正的名字在 `filename*=UTF-8''...` 里，取后者。

它没有分类接口，`/api/categories` 是 404。分类计数藏在 `/api/stats` 里，只能拿那个拼。

## redenmc

`https://redenmc.com/api/mc-services`。这个跟别的不一样，**它不是文件仓库，是生成器**。

```
GET /api/mc-services/yisibite/?lang=zh_cn&page=1&pageSize=18&order=downloads
```

`order` 取 `downloads` `createdAt` `random-extra` `upVotes`，返回 `{d[], count, downloads}`。

条目里最关键的是 `conditions`：

```json
{"x": ["max(2006)", "mod(6,0)", "min(30)"], "y": [], "z": ["max(2006)", "min(80)"]}
```

意思是这个投影的 x 必须不超过 2006、是 6 的倍数、不小于 30。真实下载是：

```
GET /api/mc-services/yisibite/{key}?xSize=126&zSize=126
```

不带 `xSize` 就是 `{"error":"Missing xSize"}`，条件不满足会告诉你哪条不满足，比如 `Condition: xSize % 6 == 0`。条件表达式只见过 `max(N)` `min(N)` `mod(M,R)` 三种写法，`_pick_size` 从较小值往上试，第一个同时满足全部条件的就用。y 轴不用管，站点只认 x 和 z。

**但 302 跳过去的是夸克分享页，不是文件。**

```
302  location: https://pan.quark.cn/s/05746cdf208c
```

分享页匿名请求会被夸克挡掉：

```
POST /1/clouddrive/file/download  ->  401 require login [pc web guest only allows single image]
```

所以 `/download` 这条路默认走不通，我给成 404 并写明原因，另开 `/source` 老实返回 `kind=pan` 加那个链接。设了 `REDAPI_QUARK_COOKIE` 之后解析器能换出直链。

搜索走另一条：`/api/mc-services/litematica/search?q=&lang=zh_cn&page=&pageSize=`。标签在 `/api/mc-services/tags`，318 个，`type` 分 `Category` 和 `Feature`。

## openstmc

`https://openstmc.com`，SPA，没有列表接口。归档页 `/archive` 是 SSR 的，全量数据塞在一个 script 里：

```html
<script id="vike_pageContext" type="application/json">{...}</script>
```

`data.items` 是数组，94 条，字段 `id name author tags description category preview display thumb filename sub_id`。那个 `data.dict` 是序列化用的字典，跟数据无关，别去解它。

下载 `GET /api/download?id={sub_id}`，会 302 到 `https://cdn.openstmc.com/https:/raw.githubusercontent.com/OpenST-mc/archive/...`。两层坑：一是它的 CDN 挑 UA，非浏览器 UA 回 429；二是 302 那个域名不在白名单里会被自己的 SSRF 挡掉。

站点对连续请求会 429，所以适配器把这份 JSON 读一次缓存在进程里，翻页和搜索都在内存里做。

## konata

`https://www.konata.cn/wiki`。直连会 RST，握手就断，不是 403。默认走 `https://r.jina.ai/{原 url}` 拿 Markdown，`REDAPI_KONATA_DIRECT=1` 可以切回直连。

百科首页和 6 个分类页里有全部条目的链接和摘要，拼成一张表缓存起来，取正文时再按 slug 单独拉一页，原样把 Markdown 放进 `extra.content`，`extra.sections` 是正文里的二级标题。

分类归属有个小坑：分类页里除了自己的条目，正文还会交叉引用别的文章。**列表项是加粗锚点** `[**标题**摘要](url)`，交叉引用是普通锚点，靠这个区分才不会把条目塞错分类。

`kind=wiki` 的条目没有 `download_url`，它是文档不是投影。

## 代下载

`/v1/items/{uid}/download` 不缓存，每次回源，上游的 `Content-Type` 和 body 原样透传，只补 `Content-Disposition` 和 `X-RedAPI-Source`。

链路是先跟适配器要**候选地址列表**（`download_candidates`），逐个试。`library` 远端模式会给全部镜像，前一个挂了换下一个，其它源只有一个。

代取有体积上限，默认 128MB，超了断开，免得上游突然甩个大文件把内存吃掉。

文件名优先用上游给的。上游给的不带后缀就按内容头补，`Rar!` → `.rar`，`PK` → `.zip`，gzip 的按适配器声明的格式走。中文名走 RFC5987 的 `filename*`，`filename="..."` 那格只放 ASCII，不然 HTTP 头塞不下。

上游 4xx/5xx 变 502，body 里带每个候选的失败原因。

## /source

`/v1/items/{uid}/source` 回答"这东西到底在哪"：

```json
{"uid": "redenmc:loopbreakerl1-5", "source": "redenmc", "kind": "pan",
 "url": "https://pan.quark.cn/s/05746cdf208c"}
```

`kind=file` 时 url 能直接 open，`kind=pan` 是网盘分享页，得人在浏览器里点。Tauri 里就是 `tauri_plugin_opener` 弹一下。

## 夸克专用接口 /v1/quark

跟 `/v1/items` 分开。items 那边只回答"东西在哪"（返回地址），真要把夸克分享变成能直接下的链接，走这组：

| 路径 | 干什么 | 要账号 |
|:---|:---|:---:|
| `GET /v1/quark/status` | 有没有配账号、缓存了几条 | 不要 |
| `GET /v1/quark/list` | 列分享目录，给 fid | 不要 |
| `GET /v1/quark/parse` | 分享 → 直链 JSON | 要 |
| `GET /v1/quark/redirect` | 同上，直接 302 | 要 |
| `GET /v1/quark/fetch` | 代下，直链不外露 | 要 |
| `POST /v1/quark/clean` | 清空转存目录 | 要 |

`url` 参数只收 `pan.quark.cn/s/<id>`，其它域名直接 400，这既是参数校验也是 SSRF 边界。

```bash
# 看看分享里有什么
curl 'http://127.0.0.1:8787/v1/quark/list?url=https://pan.quark.cn/s/05746cdf208c'

# 换直链
curl 'http://127.0.0.1:8787/v1/quark/parse?url=https://pan.quark.cn/s/...&ext=.litematic'

# 丢给下载器
curl -L -OJ 'http://127.0.0.1:8787/v1/quark/redirect?url=https://pan.quark.cn/s/...&ext=.litematic'
```

`parse` 的响应：

```json
{"kind": "direct", "mode": "save+download", "url": "https://dl-c-...",
 "file_name": "xxx.litematic", "size": 16714, "fid": "...", "expire_at": 1796..., "cached": false}
```

解不出来返 409，`reason` 写原因，不返回空字段：

```json
{"kind": "unavailable", "reason": "夸克游客拿不到非图片文件的直链..."}
```

### 为什么投影一定要账号

这事我测了半天，结论是**匿名的路关死的**，不是参数没找对。

把 `pwd_id` 和 `stoken` 同时塞进 query 和 body，确实能过夸克的参数校验，然后撞下一关：

```
401 require login [pc web guest only allows single image]
```

pc / drive / drive-m 三个入口，PC 和移动 UA 全试过，连分享根目录里那个 388MB 的 exe 也是这个报错。所以之前用它跑通的那个第三方解析服务不是免登录，是**它自己带账号**，返回里就写着 `cacheHit: true`。

再拿公共解析服务对同一个分享逐文件试，结果很干脆：

```
file  蒙古上单（原高清）.jpg   79136 字节  -> 302  拿到直链
file  xxx.litematic              16714 字节  -> 500  未登录或 Cookie 已失效
```

**跟体积无关，是类型。** 图片和视频有 H5 预览文件地址可以白嫖，投影没有预览，只能走账号。网上说的"夸克 10MiB 以下免登录"，完整说法是"小于 10MiB **且可预览**"。

### 有账号时的链路

设 `REDAPI_QUARK_COOKIE` 之后：

```
sharepage/token -> sharepage/detail 递归找文件 -> sharepage/save 转存
  -> 轮询 /task 到 status=2 -> file/sort 找回新 fid -> file/download -> download_url
```

转存落在自己盘一个叫 `redapi` 的文件夹（`REDAPI_QUARK_SAVE_DIR` 可改），不清会一直堆着，所以留了 `POST /v1/quark/clean`。直链带 `auth_key`，约 6 小时过期，结果缓存 5 小时。

没 cookie 时只有"整个分享"能交给公共解析试一下；带了 `fid` / `want` / `ext` 会直接 409，因为它做不到按文件挑。

## 跨源归并

`/v1/items` 不带 `source` 时并发打所有声明了 `list` 的适配器，每个源给 `limit` 条，合起来按 `created_at` 倒序取前 `limit` 条，`total` 是各源相加。

排序不精确，各站时间格式不统一（有的 ISO8601 带 Z，有的不带，redenmc 直接给毫秒时间戳），只是让结果别太难看。要准就指定 `source`。

`page` 在这种模式下对每个源都生效，第 2 页是"每个源的第 2 页"，不是全局第 2 页。

## 安全这边

- 出站只认 `security._ALLOWED_HOSTS` 里的域名，解析结果落在内网网段也拦，防 SSRF；
- `file://` 只有 `library` 本地模式会自己产生，还要过 `safe_path` 的前缀校验；
- `/library/*` 静态路由只在设了 `REDAPI_LIBRARY` 且目录存在时才挂；
- 限流按客户端 IP，默认 240 次每分钟；
- 设了 `REDAPI_TOKEN` 之后 `/v1/*` 全要 Bearer。
