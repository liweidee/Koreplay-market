# Koreplay 自签名插件市场

这是 `liweidee/Koreplay` 自签名版本专用的插件市场，不是 Koreplay 官方市场。
市场只收录由 `liweidee/Koreplay` 自有发布密钥签名，并与对应 Release 同批构建的本体和插件。

## 订阅地址

```text
https://liweidee.github.io/Koreplay-market/market/catalog.json
```

自签名客户端已将此地址作为首次安装时的默认订阅源。目录同时提供 `arm64-v8a` 和
`armeabi-v7a`，没有预装插件；界面、运行时和扩展均按需安装。

## 签名与兼容性

`.koreplugin` 与 APK 使用同一自有发布证书，并绑定同批宿主的 guard 哈希和接口范围。
官方 Koreplay 或鲸落影视市场中的插件不能用于本客户端，本市场的包也不能用于官方版。
由于当前与官方版使用相同安装包名而签名不同，两者互斥安装，切换前需要卸载并备份数据。
首次同步会把公开证书 SHA-256 写入目录的 `releaseCertificateSha256`；之后任何使用
另一把证书的 Release 都会被拒绝，避免两套签名的组件混入同一市场。

## 发布与同步

市场由 `liweidee/Koreplay` 仓库的 `Sync self-signed plugin market` 工作流手动触发同步：

1. 只选择 `vX.Y.Z-fork.N` 形式的正式 Release。
2. 核对源 Release 对应的成功 CI 构建记录和签名证书身份。
3. 校验 APK、插件签名、版本、guard、接口及兼容性。
4. 把新增安装包归档到本仓库的 `market/packages/`，保留旧版本，并更新
   `market/catalog.json` 和 `market/SHA256SUMS`。

## 许可证与来源

本体与插件源自 AGPL-3.0 的 Koreplay；对应完整源码与修改见
[liweidee/Koreplay](https://github.com/liweidee/Koreplay)。保留原项目的 `LICENSE`
及上游声明，本仓库不包含第三方 VPM 模块。
