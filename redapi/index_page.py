"""首页：给人和给启动器看的接口手册。

服务跑起来直接访问 `/`，不用翻 /docs 猜参数。
"""
from __future__ import annotations

from html import escape

SOURCES = [
    ("mcschematic", "MCS 蓝图站", "https://www.mcschematic.top/blueprints?acquisition=free",
     "直链 litematic"),
    ("mcimg", "MCIMG", "https://mcimg.com/category/1", "附件直链"),
    ("redstonearchive", "红石档案馆", "https://www.redstonearchive.top/gallery", "nbt 结构"),
    ("redenmc", "RedenMC", "https://redenmc.com/zh_cn/litematica", "按尺寸现场生成"),
    ("openstmc", "OpenST", "https://openstmc.com/archive", "直链 rar"),
    ("konata", "刻萌百科", "https://www.konata.cn/wiki/category/tools/", "教程 Markdown"),
    ("library", "投影库", "https://github.com/DFFurina/RedAPI-Library", "仓库文件"),
]

ENDPOINTS = [
    ("GET", "/v1/health", "存活、已注册来源、投影库模式、镜像清单"),
    ("GET", "/v1/sources", "各来源能力清单（capabilities）"),
    ("GET", "/v1/items", "列表 / 搜索，不带 source 时跨源归并"),
    ("GET", "/v1/items/{uid}", "详情。uid 形如 mcschematic:01a24793-…"),
    ("GET", "/v1/items/{uid}/download", "代理下载。镜像源会自动换下一个"),
    ("GET", "/v1/items/{uid}/preview", "代理预览图，?index=N 取第 N 张"),
    ("GET", "/v1/items/{uid}/source", "内容在哪。kind=file 直接取，kind=pan 要人点"),
    ("GET", "/v1/categories", "分类，可带 ?source="),
    ("GET", "/v1/wiki/articles", "百科条目，支持 q / category"),
    ("GET", "/v1/wiki/articles/{id}", "条目正文，Markdown 放在 extra.content"),
    ("GET", "/v1/wiki/categories", "百科分类"),
    ("GET", "/v1/quark/status", "夸克服务状态：有没有配账号、缓存几条"),
    ("GET", "/v1/quark/list", "列夸克分享目录，不需要账号"),
    ("GET", "/v1/quark/parse", "夸克分享 → 直链 JSON"),
    ("GET", "/v1/quark/redirect", "同上，直接 302 给下载器"),
    ("GET", "/v1/quark/fetch", "解析完代下，直链不外露"),
    ("POST", "/v1/quark/clean", "清空转存到网盘里的文件"),
    ("GET", "/docs", "自动生成的 OpenAPI，可以直接点着试"),
    ("GET", "/openapi.json", "给代码生成器用的 schema"),
]

PARAMS = [
    ("source", "mcschematic / mcimg / redstonearchive / redenmc / openstmc / konata / library"),
    ("q", "关键词，各源自己实现"),
    ("category", "分类 slug 或 id，各站自己的命名"),
    ("sort", "latest / oldest / popular / least_popular / featured"),
    ("format", "litematic / schem / nbt / rar"),
    ("page", "从 1 开始"),
    ("limit", "1–200，默认 24"),
]

FIELDS = ("id uid source title description category category_id tags cover_url "
          "preview_urls author author_url page_url download_url file_format file_size "
          "dim{x,y,z} block_count game_version license stats{views,downloads,likes,favourites} "
          "created_at updated_at extra")

CSS = """
:root{--bg:#0f1115;--panel:#161a21;--line:#242a34;--fg:#e6e9ef;--dim:#8b95a7;
--accent:#e8543f;--ok:#3fb950;--warn:#d29922;--mono:ui-monospace,SFMono-Regular,
"SF Mono",Menlo,Consolas,"Liberation Mono",monospace}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.65 -apple-system,
BlinkMacSystemFont,"Segoe UI","Noto Sans CJK SC","PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:1000px;margin:0 auto;padding:0 24px 96px}
header{display:flex;align-items:center;gap:20px;padding:44px 0 28px;
border-bottom:1px solid var(--line)}
header img{height:60px;width:auto;image-rendering:auto}
header h1{margin:0;font-size:27px;letter-spacing:.5px}
header p{margin:6px 0 0;color:var(--dim);font-size:14px}
.tag{display:inline-block;font:600 11px/1.6 var(--mono);padding:1px 7px;border-radius:4px;
background:#1d232c;color:var(--dim);border:1px solid var(--line);margin-left:8px;
vertical-align:middle}
h2{font-size:17px;margin:44px 0 14px;padding-bottom:8px;border-bottom:1px solid var(--line)}
h2 .n{color:var(--accent);font:600 13px var(--mono);margin-right:8px}
p.lead{color:var(--dim)}
table{width:100%;border-collapse:collapse;font-size:14px}
th{text-align:left;color:var(--dim);font-weight:500;padding:8px 10px;
border-bottom:1px solid var(--line);font-size:12.5px;letter-spacing:.4px}
td{padding:9px 10px;border-bottom:1px solid #1b2028;vertical-align:top}
tr:hover td{background:#12161c}
code{font-family:var(--mono);font-size:13px;background:#1b212b;padding:1.5px 6px;
border-radius:4px;color:#cfd6e4}
pre{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px 16px;
overflow-x:auto;font-family:var(--mono);font-size:13px;line-height:1.6;color:#cfd6e4;margin:10px 0}
pre .c{color:#6b7688}
.m{font-family:var(--mono);font-size:11.5px;font-weight:700;color:var(--ok)}
.dep{color:var(--warn)}
ul{padding-left:20px;color:var(--dim)}
li{margin:5px 0}
li b{color:var(--fg);font-weight:600}
.note{border-left:3px solid var(--accent);background:#171b22;padding:12px 16px;
border-radius:0 6px 6px 0;color:var(--dim);font-size:14px;margin:14px 0}
footer{margin-top:56px;padding-top:20px;border-top:1px solid var(--line);
color:var(--dim);font-size:13px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:10px}
a{color:#7aa8ff;text-decoration:none}
a:hover{text-decoration:underline}
"""


def _rows(rows: list[tuple[str, ...]], mono: tuple[int, ...] = ()) -> str:
    out = []
    for r in rows:
        tds = []
        for i, c in enumerate(r):
            cell = escape(c)
            if i in mono:
                cell = f"<code>{cell}</code>"
            tds.append(f"<td>{cell}</td>")
        out.append("<tr>" + "".join(tds) + "</tr>")
    return "".join(out)


def render(*, version: str, sources: list[dict], token_required: bool,
           rate: int, library_repo: str) -> str:
    src_rows = "".join(
        f'<tr><td><code>{escape(s["id"])}</code></td>'
        f'<td><a href="{escape(s["base_url"])}" target="_blank" rel="noreferrer">'
        f'{escape(s["name"])}</a></td>'
        f'<td>{escape("、".join(s["capabilities"]))}</td></tr>'
        for s in sources
    )
    ep_rows = "".join(
        f'<tr><td class="m">{m}</td><td><code>{escape(p)}</code></td><td>{escape(d)}</td></tr>'
        for m, p, d in ENDPOINTS
    )
    par_rows = _rows(PARAMS, mono=(0,))

    auth = (
        '<div class="note">这个实例开了鉴权。所有 <code>/v1/*</code> 请求要带 '
        '<code>Authorization: Bearer &lt;token&gt;</code>，或者 <code>?token=</code>。</div>'
        if token_required else
        '<div class="note">没有鉴权，但默认只监听 127.0.0.1，限流 '
        f'{rate} 次/分钟。要对外暴露先设 <code>REDAPI_TOKEN</code>。</div>'
    )

    return f"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RedAPI · 调用手册</title>
<link rel="icon" href="/assets/logo.png">
<style>{CSS}</style></head>
<body><div class="wrap">

<header>
  <img src="/assets/logo.png" alt="RedAPI">
  <div>
    <h1>RedAPI<span class="tag">v{escape(version)}</span></h1>
    <p>红石与投影社区的大一统接口 · 七个来源，一套字段</p>
  </div>
</header>

{auth}

<h2><span class="n">01</span>先跑通一条</h2>
<pre><span class="c"># 跨源搜"活塞门"</span>
curl -s 'http://127.0.0.1:8787/v1/items?q=活塞门&amp;limit=5'

<span class="c"># 只查投影库，按分类过滤</span>
curl -s 'http://127.0.0.1:8787/v1/items?source=library&amp;category=redstone&amp;limit=3'

<span class="c"># 把某个投影下下来</span>
curl -OJ 'http://127.0.0.1:8787/v1/items/library:全部的景观树/download'</pre>

<h2><span class="n">02</span>端点</h2>
<table><thead><tr><th>方法</th><th>路径</th><th>说明</th></tr></thead>
<tbody>{ep_rows}</tbody></table>

<h2><span class="n">03</span>/v1/items 的参数</h2>
<table><thead><tr><th>参数</th><th>取值</th></tr></thead><tbody>{par_rows}</tbody></table>
<p class="lead">不适用的参数各源会自己忽略，不会报错——除了 MCS 蓝图站，它对未知 query 直接 400。</p>

<h2><span class="n">04</span>返回结构</h2>
<p class="lead">条目字段是固定的，缺就是 <code>null</code>：</p>
<pre>{escape(FIELDS)}</pre>
<p class="lead">列表外面包一层：<code>{{items, total, page, limit, has_more, source}}</code>。</p>

<h2><span class="n">05</span>数据源</h2>
<table><thead><tr><th>id</th><th>站点</th><th>能力</th></tr></thead><tbody>{src_rows}</tbody></table>
<p class="lead">投影库单独放在 <a href="https://github.com/{escape(library_repo)}"
target="_blank" rel="noreferrer">{escape(library_repo)}</a>，本机没有 clone 的话会按镜像顺序去取。</p>

<h2><span class="n">06</span>几个坑</h2>
<ul>
<li><b>RedenMC 是生成器不是仓库</b>。投影按 <code>xSize</code>/<code>zSize</code> 现场算，
同一个 key 取不同尺寸是两个东西。</li>
<li><b>RedenMC 的成品在夸克网盘</b>，302 过去要登录。它的 <code>/download</code> 会 502，
<code>/source</code> 返回 <code>kind=pan</code> 加分享链接，交给系统浏览器。</li>
<li><b>刻萌百科对本机 IP 直接 RST</b>，走 <code>r.jina.ai</code> 读 Markdown，额度有限别刷。</li>
<li><b>OpenST 会 429</b>，归档页读一次就缓存在进程里。</li>
<li><b>跨源归并按 created_at 倒序</b>，各站时间格式不统一，只适合看个大概。
要准就指定 <code>source</code>。</li>
</ul>

<footer>
  <span>MIT · 数据版权归各站与原作者</span>
  <span><a href="/docs">OpenAPI</a> · <a href="/openapi.json">schema</a> ·
  <a href="https://github.com/DFFurina/RedAPI" target="_blank" rel="noreferrer">源码</a></span>
</footer>

</div></body></html>"""
