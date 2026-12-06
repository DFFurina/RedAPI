# 抓取脚本

这两个脚本是**一次性**的：把上游数据搬进仓库或者搬到本地，跑完就不用了。运行时接口不依赖它们。

## pan_quark.py —— 夸克分享免登录下载

```bash
python scripts/pan_quark.py --workers 32 --out D:\cache\projection_full.exe
```

夸克分享链不给登录态的话，单连接会被压到 30 KB/s 左右，388 MB 要跑四个小时。脚本切成 2 MB 的块并发拉，32 路能到 1.2–1.4 MB/s，十几分钟完事。

- 靠第三方解析（`lz.qaiu.top`）换直链，链接会过期，所以每次跑都重新解析；
- 每块单独 Range 请求，失败的块单独重试 4 次，仍然失败就记进 `.state.json` 等下次续传；
- 中途 Ctrl-C 没问题，重跑会读 `.state.json` 跳过已完成的块；
- `--no-resume` 强制从头来。

拿到的是个 WinRAR 自解压包。别双击运行，直接当 RAR 读：

```bash
# RAR5 数据从第 444416 字节开始，7-Zip 能直接开 .exe，不用先切
7z x projection_full.exe -oD:\cache\extract
```

Windows 自带的 `bsdtar`（libarchive 3.3.2）不认 RAR5，会报 `Unrecognized archive format`。用 7-Zip 或 UnRAR。

## build_index.py —— 生成 index.json

```bash
python scripts/build_index.py --root <投影目录> --out <投影目录>/index.json
```

投影库现在单独放在 [DFFurina/RedAPI-Library](https://github.com/DFFurina/RedAPI-Library)，
主仓库里没有这些文件。要重新生成索引，先 clone 那个仓库，再指过去：

```bash
git clone https://github.com/DFFurina/RedAPI-Library.git D:\RedAPI-Library
python scripts/build_index.py --root D:\RedAPI-Library
```

扫一遍目录，对每个 `.litematic` 解 gzip 读 NBT 头，抠出 `Metadata` 里的：

- `EnclosingSize` → `dim.x/y/z`
- `TotalBlocks` → `block_count`
- `Name` → `meta_title`（**不是** `title`，见下）
- `Author` → `author`

`title` 一律用文件名。原因：这批投影的 `Metadata.Name` 里塞满了上传者的免责声明和引流文案，有的长达一百多字，拿来当标题没法看。原文留在 `meta_title` 里不丢。

大文件（`Regions`、`BlockStates`、`Palette` 这几段）只挪指针不解析，否则 10049 个文件要跑十几分钟。现在全量约 160 秒，绝大部分时间花在算 sha1 上。

`--no-hash` 跳过 sha1，能快一截。

NBT 读取器是手写的，只实现到够用为止：`scripts/build_index.py` 里的 `NBT` 类，支持全部 12 种 tag，列表和复合嵌套都走 `skip_payload` 递归跳过。

重名文件（不同目录下同名）从第二个起 id 加 `~2`、`~3`。
