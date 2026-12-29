# 鲸落影视 JLPlay 插件市场

鲸落影视（JLPlay，`com.hjdhnx.whalefall`）未内置插件的订阅源。鲸落影视 APK 已内置预装
`ui`、`media3`、`java`、`quickjs`、`python` 五个插件；本市场提供其余插件，按需安装：

| 插件 | 说明 |
| --- | --- |
| `ijk` | IJK 播放器 |
| `node` | Node.js 运行时 |
| `zhuiju` | 追剧 |
| `nodeprojects` | Node.js 项目管理器 |
| `ssh` | SSH 管理（终端/SFTP/Docker，移植自 koreplay-plugin-sdk） |
| `webpages` | 网页（底部导航浏览，移植自 koreplay-plugin-sdk） |
| `novel` | 小说（阅读扩展，须在「特殊源归类」加小说源） |
| `comic` | 漫画（阅读扩展，须在「特殊源归类」加漫画源） |
| `audio` | 听书（阅读扩展，须在「特殊源归类」加听书源） |
| `demo` | 计算器 Demo |
| `jingyu` | 鲸语（深海打宝小游戏，`kind: vpm` 影视+模块） |

仅提供 `arm64-v8a` 版，与鲸落影视 arm64 本体配套。

## 订阅地址

在鲸落影视的插件市场里把订阅源填为：

```
https://raw.githubusercontent.com/hjdhnx/JLPlay-market/main/market/catalog.json
```

## 为什么不能用官方市场

`.koreplugin` 插件包绑定宿主的正式签名证书与 `libmobile_guard.so` 的精确哈希。
鲸落影视使用自有正式签名，官方 Koreplay 市场的插件装不上；本市场的插件与鲸落影视
本体同批 CI 构建、同一签名，`catalog.json` 里也带了配套的 `guardSha256`，
市场页会据此判断是否需要先升级本体。

## 同步机制

不需要手动搬插件。`.github/workflows/sync-market.yml` 会：

- 每天 09:17（Asia/Shanghai）自动检查 [hjdhnx/Koreplay](https://github.com/hjdhnx/Koreplay)
  的最新发行版；也可以在 Actions 页手动 `Run workflow` 立即同步（可指定源标签）。
- 下载未内置插件，逐个校验 `plugin.json`（包名、正式签名指纹、版本、guard 一致性），
  校验不过就中止，不发布。
- 把插件发布到本仓库的 Release（标签 `plugins-<插件版本>`），并重新生成
  `market/catalog.json` 提交回 `main`。旧版本条目保留，老本体仍能选到配套版本。

所以鲸落影视每次发版后，市场最迟次日上午自动跟上；想立刻跟上就手动跑一次工作流。

## 许可证与来源

插件源自 [Koreplay](https://github.com/hjdhnx/Koreplay/tree/feat/arm64-seed-core)
（上游 [ingriddaleusag-dotcom/Koreplay](https://github.com/ingriddaleusag-dotcom/Koreplay)）；
`ssh` 与 `webpages` 源码移植自上游
[koreplay-plugin-sdk](https://github.com/ingriddaleusag-dotcom/koreplay-plugin-sdk)
的 `plugins/`，与本体同批构建封包。
按 AGPL-3.0 分发，见 [LICENSE](LICENSE)；对应源码即上链的 fork 分支。
本市场是鲸落影视的自有订阅源，不是 Koreplay 官方市场。

## vpm 条目（kind: vpm）

除 `.koreplugin` 外，目录支持影视+ VPM 模块条目：`kind` 为 `vpm`，带
`moduleId`（模块 `module.json` 的 id）；版本项 `abi` 为 `any`、带模块
`sdk` 版本，**不带 `guardSha256`**（不绑定本体签名/guard，模块自带签名）。
`url` 可指向外部仓库 Release 直链。vpm 条目由人工维护，
`tools/sync_market.py` 每日同步时会原样保留，不会被刷掉。
客户端安装 vpm 条目时走扩展模块安装流程（校验 sha256 后按 .vpm 安装）。
