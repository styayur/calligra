<h1 align="center">
  <img src="apps/web/public/icons/calligra-192.png" alt="" width="40" height="40"><br>
  Calligra
</h1>

<p align="center">开源东亚书法工作台，用于集字、补字和发布作品。</p>

<p align="center">
  <a href="https://styayur.github.io/calligra/"><img src="https://img.shields.io/badge/Web-Open-345747" alt="打开工作台"></a>
  <a href="https://github.com/styayur/calligra/releases/latest"><img src="https://img.shields.io/github/v/release/styayur/calligra?label=Release" alt="最新发行版"></a>
  <a href="https://github.com/styayur/calligra/actions/workflows/ci.yml?query=branch%3Amain"><img src="https://github.com/styayur/calligra/actions/workflows/ci.yml/badge.svg?branch=main" alt="自动化验收"></a>
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a>
</p>

[0.12.0 · 语料与美学](docs/CORPUS_AESTHETICS_012.md) · [历史字库](docs/CORPUS.md) · [API v1](docs/EXTENSIONS.md) · [发行说明](release/RELEASE_NOTES_0.12.0.md)

[七组对照作品与可编辑工程](https://github.com/styayur/calligra/releases/download/v0.12.0-rc.1/calligra-original-layout-v12.zip)中含待校释文。使用待校包集字时须明确选库，逐字核对原页。清理存储前先备份个人资料。

## 作品示例

[![中文草书长卷](docs/assets/screenshots/chinese-long-scroll.png)](docs/assets/screenshots/chinese-long-scroll.png)

| 韩文竖排 | 日文假名竖排 |
| :---: | :---: |
| [![韩文竖排](docs/assets/screenshots/korean-vertical.png)](docs/assets/screenshots/korean-vertical.png) | [![日文假名竖排](docs/assets/screenshots/japanese-kana.png)](docs/assets/screenshots/japanese-kana.png) |

- 选择智能混排、中国书法、日本書道或 한국 서예，输入原文生成作品。日文竖排、纵中横、连字和异体字序列可在高级排版中使用。
- 查看补字的来源和许可。同字原帖、数字字体和 IDS 部件合成各有标记，变更原文身份的候选由你确认。历史 OCR 仍为实验功能。
- 保存工程继续编辑，或导出 PNG 与混合 PDF。PDF 内含字体矢量和原分辨率裁片。长卷可导出一个多页 PDF，也可导出 PNG ZIP。

Windows、macOS 和 Linux 可使用 [PWA](https://styayur.github.io/calligra/)，独立部署请通过 localhost 提供解压后的 Web ZIP，直接打开 index.html 无法安装 PWA。Android 7.0+ 可使用 [签名 APK](https://github.com/styayur/calligra/releases/latest)。联网准备离线字体后即可断网创作。更换浏览器配置或站点来源前，请先备份工程和个人字库。字体工坊和 DOCX/ODT 转换需要 [本机 Companion](docs/PWA_COMPANION.md)。

[字库来源与许可](docs/DATA_SOURCES.md) · [历史 OCR 评测](docs/HISTORICAL_OCR.md) · [迁移和备份](docs/MIGRATIONS.md) · [参与开发](CONTRIBUTING.md)

程序采用 GPL-3.0-or-later，各字库和素材保留独立的授权与署名要求。请用 Release 的 SHA256SUMS.txt 核对安装包。

[指定应用文件的 AGPL 许可选项](APPLICATION-LICENSE.md)
