# Android

从 [Latest](https://github.com/styayur/calligra/releases/latest) 获取正式 APK 和 SHA256SUMS.txt。0.12.0 沿用应用 ID `io.github.styayur.calligraphystudio` 与生产证书，版本码 15。覆盖安装前备份工程和个人库。证书 SHA-256 为 `a65f5079bbcc7762fca3a8877dee0cf11edd7a490c8ab3069ed4ee918666d0cb`。签名或校验不匹配时停止安装。

源码支持 Android 7.0+。开发构建需要 Node.js 22+、Java 21、Android SDK 36 和 build-tools 36.0.0：

```sh
cd apps/web
npm ci
npm run cap:sync
cd android
./gradlew assembleRelease
```

Windows 使用 `gradlew.bat assembleRelease`。未配置生产签名时生成的 APK 仅供开发预览。
生产签名配置、证书校验及升级兼容性见[签名说明](../../docs/RELEASE_SIGNING_0.7.1.md)。

模拟器与物理设备分开验收，见[真机清单](../../docs/CORPUS_AESTHETICS_012.md#stable)。
变更签名可能要求卸载旧版；卸载前务必导出项目备份。

[v0.6.0 历史预览版](https://github.com/styayur/calligraphy-studio/releases/tag/v0.6.0) 使用不同签名，不能保证原地升级。请先导出项目。
