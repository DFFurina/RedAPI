# Rust 接入

`rust/redapi` 是一个独立 crate，不依赖 Python 进程内的任何东西，只跟 RedAPI 的 HTTP 接口说话。默认 `reqwest 0.11` + `rustls`，和 RTLauncher 的 `src-tauri/Cargo.toml` 版本一致，不会因为 rustls/openssl 打架。

## 装进 RTLauncher

把 `rust/redapi` 整个目录复制到 `src-tauri/vendor/redapi`，然后：

```toml
# src-tauri/Cargo.toml
[dependencies]
redapi = { path = "vendor/redapi" }
```

`tauri build` 的时候一起编进去，不额外起进程。

## 起服务

RedAPI 是独立进程。启动器里有两种做法：

- 打包时把 `redapi` 的 wheel 用 sidecar 塞进去，启动时拉起来；
- 或者部署一台公网机器，客户端只填 base URL。

第一种 `tauri.conf.json` 里加：

```json
{
  "bundle": {
    "externalBin": ["binaries/redapi"]
  }
}
```

`binaries/redapi-x86_64-pc-windows-msvc.exe` 用 `pyinstaller --onefile` 打，或者干脆拿 `python -m redapi` 套个 shell。

## 基本用法

```rust
use redapi::{Client, ItemQuery, WikiQuery};

let c = Client::new("http://127.0.0.1:8787")?;

// 跨源搜
let p = c.items(&ItemQuery::new().q("世吞").limit(20)).await?;
println!("{} 条，共 {:?}", p.items.len(), p.total);

// 指定来源 + 排序 + 格式
let p = c.items(
    &ItemQuery::new()
        .source("mcschematic")
        .sort("popular")
        .format("litematica")
        .page(2)
        .limit(50)
).await?;

for it in &p.items {
    println!("{} | {} | {:?}x{:?}x{:?}",
        it.uid(), it.title,
        it.dim.as_ref().and_then(|d| d.x),
        it.dim.as_ref().and_then(|d| d.y),
        it.dim.as_ref().and_then(|d| d.z));
}
```

## 下载

```rust
// 一口气拿到内存，适合预览图
let bytes = c.preview_bytes(&it.uid(), 0).await?;

// 落盘，目录自动建
let n = c.download_to(&it.uid(), "D:/rtl/projections/a.litematic").await?;

// 带进度，给 UI 用
c.download_with_progress(&it.uid(), "D:/rtl/projections/a.litematic", |p| {
    println!("{:.1}% ({:?}/{:?})", p.ratio() * 100.0, p.got, p.total);
}).await?;

// 批量，失败不中断
let (ok, bad) = c.download_many(&uids, "D:/rtl/projections").await;
```

`download_many` 返回 `(成功的路径列表, [(uid, 错误信息)])`，中途单个失败不影响后面的。

有的条目的成品不在能直下的位置（RedenMC 放在夸克网盘），下载会失败。先把位置问出来，判断一下再决定是下载还是甩给浏览器：

```rust
let loc = c.source(&it.uid()).await?;
if loc.needs_browser() {
    // kind=pan，交给系统浏览器
    open_url(&loc.url);
} else {
    c.download_to(&it.uid(), path).await?;
}
```

## Tauri command

```rust
#[tauri::command]
async fn list_projections(q: String, page: u32) -> Result<Vec<redapi::Item>, String> {
    let c = redapi::Client::local().map_err(|e| e.to_string())?;
    c.items(&redapi::ItemQuery::new().q(q).page(page).limit(24))
        .await
        .map(|p| p.items)
        .map_err(|e| e.to_string())
}
```

`Item` 是 `Serialize`，直接当返回值前端就能用。

## 错误处理

`redapi::Error` 三个常用判断：

- `is_not_found()` —— uid 拼错或者上游删了，UI 上提示「没找到」就行；
- `retryable()` —— 网络抖动 / 429 / 5xx，客户端内部已经重试过 `retries` 次，还失败就弹重试按钮；
- 其余（`Json` / `Url` / `Io`）基本都是自己代码的问题，`log::error!` 打出来。

```rust
match c.download_to(&uid, path).await {
    Ok(_) => {}
    Err(e) if e.is_not_found() => warn!("投影已被删除"),
    Err(e) if e.retryable() => warn!("网络问题，稍后重试: {e}"),
    Err(e) => error!("下载失败: {e}"),
}
```

## 超时与重试

```rust
let c = Client::builder("http://127.0.0.1:8787")
    .timeout(std::time::Duration::from_secs(15))
    .retries(5)
    .build()?;
```

默认 30s 超时、3 次指数退避（400ms 起）。下载大文件建议单独把 timeout 调大，`download_with_progress` 用的是 client 的全局 timeout。
