<p align="center"><a href="https://radler-labs.de"><img src="assets/readme-banner.png" alt="UDM WAN Speed Monitor 2.0 · Radler Labs" width="100%"></a></p>

# UDM WAN Speed Monitor

[![Download](https://img.shields.io/badge/Download-最新版-3c88fd?style=for-the-badge&logo=windows&logoColor=white&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)
[![Microsoft Store で入手](https://img.shields.io/badge/-Microsoft%20Store-3c88fd?style=for-the-badge&logo=microsoftstore&logoColor=white&labelColor=080f18)](https://apps.microsoft.com/detail/9NK6ZGQM899R)
[![Build](https://img.shields.io/github/actions/workflow/status/maxxxxter/udm-wan-speed-monitor/build.yml?style=for-the-badge&label=Build&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml)
[![GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-3a4c63?style=for-the-badge&labelColor=080f18)](LICENSE)

[Deutsch](README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Português](README.pt.md) · **日本語** · [한국어](README.ko.md) · [繁體中文](README.zh.md) · [プロジェクトページ](https://radler-labs.de)

UniFi Dream Machine のインターネット回線を流れるデータをリアルタイムで表示する Windows デスクトップアプリです。WAN ごとのダウンロード、アップロード、Ping、どの回線が使用中か、契約プランの使用率、大量通信デバイス、回線の障害がわかります。UDM、UDM Pro、UDM SE、UDM Pro Max、UCG、UXG に対応。無料、オープンソース、アカウント不要、クラウドなし。

![UDM WAN Speed Monitor 2.0](assets/screenshot-2.0-unifi.png)

## ダウンロード

**[⬇ 最新版](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)** · **[Microsoft Store で入手](https://apps.microsoft.com/detail/9NK6ZGQM899R)**

- **インストーラー (MSI)**: 現在のユーザーだけにインストール。管理者権限は不要で、スタートメニュー登録ときれいなアンインストールに対応。
- **ポータブル (ZIP)**: 展開して起動するだけ。設定と履歴は EXE の隣の「Daten」フォルダーに保存され、USB メモリに最適。
- **単体 EXE**: プログラム本体のみ。スクリプトや内蔵アップデーター向け。

ファイルはまだコード署名されていないため、初回起動時に Windows SmartScreen が警告することがあります。「詳細情報」→「実行」を選んでください。各ファイルは `SHA256SUMS.txt` で確認できます。

## 機能

- **リアルタイム**: UDM のイベントストリームでいくつでも WAN のダウンロード、アップロード、Ping を表示。予備として定期取得も。回線ごとに使用中、予備、オフラインを表示。
- **大量通信デバイス**: 各行が通信量の割合で埋まり、50 % を超えると稲妻付きで赤に、上位 3 台に炎。右下の小さな角でさらに 3 台を展開。
- **正直なスピードテスト**: テスト中の他デバイスの通信を差し引きます。予定テストは回線が空くのを待ちます。任意・実験的：UniFi のルールで他のデバイスを一時的に制限。
- **Bufferbloat、ジッター、ロス**: 各テストで A+〜F の評価、前後比較付きの Smart Queues アドバイザー、原因を示すリアルタイム混雑警告。
- **障害とアラート**: 障害、フェイルオーバー、新しいパブリック IP、低速回線を Windows 通知で。任意で Webhook（ntfy、Discord、Home Assistant）、ワンクリックテスト付き。
- **レポート**: ドイツ規制当局の基準によるプランレポート、週次レポート、稼働率 %、時間帯別ヒートマップ、上限付き月間通信量。
- **テーマ**: UniFi（標準）、メタリックな Silberpfeil、Neon、Graphite、ライト、ハイコントラスト、Terminal、Hacker、Radler Labs。エディターで作成、インポート、共有。
- **複数ルーターと予備ルーター**: メインルーターに加えて最大 4 台を 1 つの画面に。各ルーターは並行監視か、切り替わったときに通知する予備ルーターとして動作し、削除せずにオフにできます。
- **開いた錠前**: デバイスが暗号化されていない通信 (HTTP、FTP、Telnet、TLS なしのメール) を大量にインターネットへ送ると小さな錠前が表示されます。アプリは内容を見ず、UDM のトラフィック識別の結果だけを使います。
- **その他**: 最大 4 台のルーター、API キーまたは閲覧のみアカウントでログイン、Home Assistant 自動検出付き MQTT、Prometheus エンドポイント、ピン、タスクバー表示、ミニウィンドウ、DNS チェック、結果カード、省電力、自動更新、11 言語、ポータブルモード、デモモード（`--demo`）。

![Mini · simple · standard · full](assets/readme-modes.png)

![大量通信デバイスを展開](assets/screenshot-2.0-grossverbraucher.png)

![Silberpfeil テーマ](assets/screenshot-2.0-silberpfeil.png)

![Bufferbloat アドバイザー](assets/screenshot-2.0-ratgeber.png)

![説明付きの開いた錠前](assets/screenshot-2.0-schloss.png)

![文字の雨 (オフ可) 付きの Hacker テーマ](assets/screenshot-2.0-hacker.png)

## 設定方法

1. UniFi Network の *設定 › Control Plane › Integrations* で **API キー** を作成するか、*管理者とユーザー* で **閲覧のみ** 権限の **ローカル** アカウントを 2FA なしで作成します。
2. アプリを起動し、*設定 › 接続* でルーターの IP（例：`192.168.1.1`）とキー、またはユーザー名とパスワードを入力します。
3. **接続をテスト** をクリックし、**保存** します。

パスワードと API キーは Windows DPAPI で暗号化され、あなたの PC でのみ読み取れます。アプリはルーターを一切変更しません。

## プライバシー

- すべての計測値はあなたの PC 上の SQLite ファイルに保存されます。アカウントなし、クラウドなし、テレメトリーなし。
- インターネットに送られるのは、選んだ宛先への Ping と GitHub での更新確認（オフにできます）だけです。
- Webhook、MQTT、Prometheus、DNS チェックはオンにしたときだけ動作します。
- 診断や設定のエクスポートにパスワードや API キーは含まれません。
- 更新はあなたの確認後にのみダウンロードされ、リリースのチェックサムで検証されます。

## 翻訳

各言語は [`wanmonitor/locales/`](wanmonitor/locales/) にある 1 つの JSON ファイルです。キーはドイツ語の原文、値が翻訳です。`{name}` などのプレースホルダーはそのまま残してください。アプリのデータフォルダーの `locales/` に自分のファイルを置くと、言語一覧に表示されます。新しい言語のプルリクエストを歓迎します。`python -m pytest tests/test_i18n.py` で完全性を確認できます。

## ソースから実行

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m wanmonitor           # または：python app.py
python -m wanmonitor --demo    # サンプルデータ、ルーター不要
python -m pytest               # テストを実行
```

リリース用 EXE：`build_release.ps1`、MSI：`build_msi.ps1`。git タグ `v2.0.10` を付けると GitHub Actions で EXE をビルドし、チェックサム付きで公開します。

## ダウンロードの検証

ファイルの SHA256 チェックサムをリリースの `SHA256SUMS.txt` と比較してください：

```powershell
Get-FileHash .\udm-wan-speed-monitor-2.0.10.exe -Algorithm SHA256
```

## 姉妹プロジェクト

[NightmareCatcher](https://github.com/maxxxxter/NightmareCatcher) は家庭内ネットワーク全体のラグを調べるツールで、複数の PC のエージェントとブラウザーのダッシュボードを使います。Speed Monitor は常に開いておくウィンドウ、NightmareCatcher は原因を探すための道具です。

## ライセンス

**GPL-3.0-or-later**, © [Radler Labs](https://radler-labs.de) (Marc Radler)。コミュニティから、コミュニティのために：自由に使用、改変、フォーク、共有できます。独自版を配布する場合は、そのソースも GPL で公開し、作者を明記してください。1.x までのバージョンは CC BY 4.0 で公開されており、そのままです。Ubiquiti の公式製品ではありません。

---

<p align="center"><sub><a href="https://radler-labs.de">~/radler-labs</a> · // originals come in blue. copies come in green.</sub></p>

<!-- Looking for green? Hope springs eternal. 💙 -->
