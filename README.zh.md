<p align="center"><a href="https://radler-labs.de"><img src="assets/readme-banner.png" alt="UDM WAN Speed Monitor 2.0 · Radler Labs" width="100%"></a></p>

# UDM WAN Speed Monitor

[![Download](https://img.shields.io/badge/Download-最新版本-3c88fd?style=for-the-badge&logo=windows&logoColor=white&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)
[![從 Microsoft Store 取得](https://img.shields.io/badge/-Microsoft%20Store-3c88fd?style=for-the-badge&logo=microsoftstore&logoColor=white&labelColor=080f18)](https://apps.microsoft.com/detail/9NK6ZGQM899R)
[![Build](https://img.shields.io/github/actions/workflow/status/maxxxxter/udm-wan-speed-monitor/build.yml?style=for-the-badge&label=Build&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml)
[![GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-3a4c63?style=for-the-badge&labelColor=080f18)](LICENSE)

[Deutsch](README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Português](README.pt.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · **繁體中文** · [專案頁面](https://radler-labs.de)

即時顯示 UniFi Dream Machine 網路線路流量的 Windows 桌面應用程式：每條 WAN 的下載、上傳與 Ping，哪條線路正在使用、方案用了多少、誰用最多流量，以及線路何時中斷。支援 UDM、UDM Pro、UDM SE、UDM Pro Max、UCG 與 UXG。免費、開放原始碼、免帳號、無雲端。

![UDM WAN Speed Monitor 2.0](assets/screenshot-2.0-unifi.png)

## 下載

**[⬇ 最新版本](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)** · **[從 Microsoft Store 取得](https://apps.microsoft.com/detail/9NK6ZGQM899R)**

- **安裝程式 (MSI)**: 只為目前的使用者安裝，不需要系統管理員權限，含開始功能表項目與乾淨的解除安裝。
- **可攜版 (ZIP)**: 解壓縮即可執行。設定與歷史記錄存在 EXE 旁的「Daten」資料夾，適合放在隨身碟。
- **單一 EXE**: 只有程式本身，供指令碼與內建更新使用。

檔案尚未進行程式碼簽章，因此首次啟動時 Windows SmartScreen 可能會警告：請按「其他資訊」再按「仍要執行」。每個檔案都可用 `SHA256SUMS.txt` 驗證。

## 功能

- **即時**: 透過 UDM 事件串流顯示任意數量 WAN 的下載、上傳與 Ping，並以定期查詢作為備援。每條線路顯示使用中、備援、離線狀態。
- **大流量裝置**: 每列依流量佔比填滿，超過 50 % 變紅並出現閃電，前 3 名有火焰。右下角的小角落可再展開三台。
- **誠實的速度測試**: 扣除測試期間其他裝置的流量。排程測試會等線路空閒。選用且實驗性：以 UniFi 規則暫時限制其他裝置。
- **Bufferbloat、抖動、遺失**: 每次測試給 A+ 到 F 評等，Smart Queues 顧問附前後比較，並有指出原因的即時壅塞警告。
- **中斷與警示**: 中斷、切換、新公用 IP 或線路過慢時發出 Windows 通知。可選 Webhook（ntfy、Discord、Home Assistant），附一鍵測試。
- **報告**: 依德國主管機關標準的方案報告、每週報告、可用率 %、各時段熱圖、含上限的每月流量。
- **主題**: UniFi（預設）、金屬感 Silberpfeil、Neon、Graphite、淺色、高對比、Terminal、Hacker、Radler Labs。可在編輯器中建立、匯入與分享。
- **多台路由器與備援路由器**: 主路由器再加最多 4 台，集中在同一視窗。每台可平行監看，或作為接手時會通知的備援路由器，也能停用而不必刪除。
- **開啟的鎖**: 當裝置向網際網路傳送大量未加密流量（HTTP、FTP、Telnet、未加密郵件）時，會出現一個小鎖。App 從不查看內容，只使用 UDM 流量識別回報的結果。
- **更多**: 最多 4 台路由器，以 API 金鑰或僅檢視帳號登入，含 Home Assistant 自動探索的 MQTT、Prometheus 端點、圖釘、工作列顯示、迷你視窗、DNS 檢查、結果卡、省電、自動更新、11 種語言、可攜模式、示範模式（`--demo`）。

![Mini · simple · standard · full](assets/readme-modes.png)

![展開大流量裝置](assets/screenshot-2.0-grossverbraucher.png)

![Silberpfeil 主題](assets/screenshot-2.0-silberpfeil.png)

![Bufferbloat 顧問](assets/screenshot-2.0-ratgeber.png)

![附說明的開啟的鎖](assets/screenshot-2.0-schloss.png)

![可關閉字元雨的 Hacker 佈景主題](assets/screenshot-2.0-hacker.png)

## 設定

1. 在 UniFi Network 的 *設定 › Control Plane › Integrations* 建立 **API 金鑰**，或在 *管理員與使用者* 建立 **僅檢視** 角色、未開 2FA 的 **本機** 帳號。
2. 啟動應用程式，在 *設定 › 連線* 輸入路由器 IP（例如 `192.168.1.1`）以及金鑰或使用者名稱與密碼。
3. 點 **測試連線**，再點 **儲存**。

密碼與 API 金鑰以 Windows DPAPI 加密，只能在你的電腦上讀取。應用程式不會更改路由器上的任何設定。

## 隱私

- 所有量測值都存在你電腦上的 SQLite 檔案。免帳號、無雲端、無遙測。
- 只有對所選目標的 Ping 與 GitHub 更新檢查（可關閉）會連上網際網路。
- Webhook、MQTT、Prometheus 與 DNS 檢查只在你開啟時執行。
- 診斷與設定匯出絕不包含密碼或 API 金鑰。
- 更新只在你確認後下載，並以版本的校驗碼驗證。

## 翻譯

每種語言是 [`wanmonitor/locales/`](wanmonitor/locales/) 中的一個 JSON 檔。鍵是德文原文，值是翻譯，請保留 `{name}` 等佔位符。把自己的檔案放到應用程式資料夾的 `locales/`，就會出現在語言清單中。歡迎以 pull request 提交新語言；`python -m pytest tests/test_i18n.py` 會檢查是否完整。

## 從原始碼執行

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m wanmonitor           # 或：python app.py
python -m wanmonitor --demo    # 範例資料，不需路由器
python -m pytest               # 執行測試
```

發行版 EXE：`build_release.ps1`，MSI：`build_msi.ps1`。加上 git 標籤 `v2.0.10` 後，GitHub Actions 會建置 EXE 並附上校驗碼發布。

## 驗證下載

將檔案的 SHA256 校驗碼與發行版中的 `SHA256SUMS.txt` 比對：

```powershell
Get-FileHash .\udm-wan-speed-monitor-2.0.10.exe -Algorithm SHA256
```

## 姊妹專案

[NightmareCatcher](https://github.com/maxxxxter/NightmareCatcher) 以多台電腦上的代理程式和瀏覽器儀表板，追查整個家用網路的延遲。Speed Monitor 是一直開著的視窗，NightmareCatcher 是找出原因的工具。

## 授權

**GPL-3.0-or-later**, © [Radler Labs](https://radler-labs.de) (Marc Radler)。來自社群，回饋社群：你可以自由使用、修改、分支與分享。若散布自己的版本，也必須以 GPL 公開其原始碼並標明作者。1.x 以前的版本以 CC BY 4.0 發布，維持不變。非 Ubiquiti 官方產品。

---

<p align="center"><sub><a href="https://radler-labs.de">~/radler-labs</a> · // originals come in blue. copies come in green.</sub></p>

<!-- Looking for green? Hope springs eternal. 💙 -->
