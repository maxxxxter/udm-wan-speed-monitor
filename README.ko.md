<p align="center"><a href="https://radler-labs.de"><img src="assets/readme-banner.png" alt="UDM WAN Speed Monitor 2.0 · Radler Labs" width="100%"></a></p>

# UDM WAN Speed Monitor

[![Download](https://img.shields.io/badge/Download-최신%20버전-3c88fd?style=for-the-badge&logo=windows&logoColor=white&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)
[![Microsoft Store에서 받기](https://img.shields.io/badge/-Microsoft%20Store-3c88fd?style=for-the-badge&logo=microsoftstore&logoColor=white&labelColor=080f18)](https://apps.microsoft.com/detail/9NK6ZGQM899R)
[![Build](https://img.shields.io/github/actions/workflow/status/maxxxxter/udm-wan-speed-monitor/build.yml?style=for-the-badge&label=Build&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml)
[![GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-3a4c63?style=for-the-badge&labelColor=080f18)](LICENSE)

[Deutsch](README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Português](README.pt.md) · [日本語](README.ja.md) · **한국어** · [繁體中文](README.zh.md) · [프로젝트 페이지](https://radler-labs.de)

UniFi Dream Machine의 인터넷 회선으로 오가는 트래픽을 실시간으로 보여 주는 Windows 데스크톱 앱입니다. WAN별 다운로드, 업로드, 핑, 어느 회선이 사용 중인지, 요금제를 얼마나 쓰는지, 누가 가장 많이 쓰는지, 회선이 언제 끊겼는지 알 수 있습니다. UDM, UDM Pro, UDM SE, UDM Pro Max, UCG, UXG에서 작동합니다. 무료, 오픈 소스, 계정 없음, 클라우드 없음.

![UDM WAN Speed Monitor 2.0](assets/screenshot-2.0-unifi.png)

## 다운로드

**[⬇ 최신 버전](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)** · **[Microsoft Store에서 받기](https://apps.microsoft.com/detail/9NK6ZGQM899R)**

- **설치 프로그램 (MSI)**: 현재 사용자에게만 설치하며 관리자 권한이 필요 없습니다. 시작 메뉴 항목과 깔끔한 제거를 지원합니다.
- **포터블 (ZIP)**: 압축을 풀고 실행하면 끝. 설정과 기록은 EXE 옆 "Daten" 폴더에 저장되어 USB 메모리에 적합합니다.
- **단일 EXE**: 프로그램 파일만. 스크립트와 내장 업데이터용입니다.

파일에 아직 코드 서명이 없어 처음 실행할 때 Windows SmartScreen이 경고할 수 있습니다. "추가 정보"를 누른 뒤 "실행"을 선택하세요. 각 파일은 `SHA256SUMS.txt`로 확인할 수 있습니다.

## 기능

- **실시간**: UDM 이벤트 스트림으로 원하는 만큼의 WAN에 대해 다운로드, 업로드, 핑을 표시하고, 예비로 주기적 조회도 합니다. 회선별 사용 중, 대기, 오프라인 상태.
- **대량 사용 기기**: 각 행이 트래픽 비율만큼 채워지고, 50 %를 넘으면 번개와 함께 빨갛게, 상위 3대에는 불꽃. 오른쪽 아래 작은 모서리로 3대를 더 펼칩니다.
- **정직한 속도 테스트**: 테스트 중 다른 기기의 트래픽을 빼고 계산합니다. 예약 테스트는 회선이 한가할 때까지 기다립니다. 선택·실험적: UniFi 규칙으로 다른 기기를 잠시 제한.
- **Bufferbloat, 지터, 손실**: 테스트마다 A+~F 등급, 전후 비교가 있는 Smart Queues 도우미, 원인을 알려 주는 실시간 혼잡 경고.
- **장애와 알림**: 장애, 페일오버, 새 공인 IP, 느린 회선을 Windows 알림으로. 선택적으로 Webhook(ntfy, Discord, Home Assistant), 원클릭 테스트 포함.
- **보고서**: 독일 규제 기관 기준의 요금제 보고서, 주간 보고서, 가용률 %, 시간대별 히트맵, 한도가 있는 월 사용량.
- **테마**: UniFi(기본), 메탈릭 Silberpfeil, Neon, Graphite, 라이트, 고대비, Terminal, Hacker, Radler Labs. 편집기에서 만들고 가져오고 공유하세요.
- **여러 라우터와 예비 라우터**: 메인 라우터와 최대 4대를 한 창에서. 각 라우터는 병렬로 감시하거나, 트래픽을 넘겨받으면 알려 주는 예비 라우터로 동작하며 삭제하지 않고 끌 수 있습니다.
- **열린 자물쇠**: 기기가 암호화되지 않은 트래픽(HTTP, FTP, Telnet, TLS 없는 메일)을 인터넷으로 많이 보내면 작은 자물쇠가 나타납니다. 앱은 내용을 보지 않고 UDM의 트래픽 식별 결과만 사용합니다.
- **그 밖에**: 라우터 최대 4대, API 키 또는 보기 전용 계정 로그인, Home Assistant 자동 검색 MQTT, Prometheus 엔드포인트, 핀, 작업 표시줄 표시, 미니 창, DNS 점검, 결과 카드, 절전, 자동 업데이트, 11개 언어, 포터블 모드, 데모 모드(`--demo`).

![Mini · simple · standard · full](assets/readme-modes.png)

![대량 사용 기기 펼침](assets/screenshot-2.0-grossverbraucher.png)

![Silberpfeil 테마](assets/screenshot-2.0-silberpfeil.png)

![Bufferbloat 도우미](assets/screenshot-2.0-ratgeber.png)

![설명이 있는 열린 자물쇠](assets/screenshot-2.0-schloss.png)

![문자 비(끌 수 있음)가 있는 Hacker 테마](assets/screenshot-2.0-hacker.png)

## 설정

1. UniFi Network의 *설정 › Control Plane › Integrations*에서 **API 키**를 만들거나, *관리자 및 사용자*에서 2FA 없이 **보기 전용** 역할의 **로컬** 계정을 만드세요.
2. 앱을 실행하고 *설정 › 연결*에서 라우터 IP(예: `192.168.1.1`)와 키 또는 사용자 이름과 비밀번호를 입력하세요.
3. **연결 테스트**를 클릭한 다음 **저장**하세요.

비밀번호와 API 키는 Windows DPAPI로 암호화되어 당신의 PC에서만 읽을 수 있습니다. 앱은 라우터를 전혀 바꾸지 않습니다.

## 개인정보

- 모든 측정값은 PC의 SQLite 파일에 남습니다. 계정 없음, 클라우드 없음, 원격 측정 없음.
- 인터넷으로 나가는 것은 선택한 대상으로의 핑과 GitHub 업데이트 확인(끌 수 있음)뿐입니다.
- Webhook, MQTT, Prometheus, DNS 점검은 켰을 때만 작동합니다.
- 진단 및 설정 내보내기에는 비밀번호나 API 키가 절대 포함되지 않습니다.
- 업데이트는 확인 후에만 다운로드되며 릴리스 체크섬으로 검증됩니다.

## 번역

각 언어는 [`wanmonitor/locales/`](wanmonitor/locales/)의 JSON 파일 하나입니다. 키는 독일어 원문, 값은 번역이며 `{name}` 같은 자리 표시자는 그대로 두세요. 앱 데이터 폴더의 `locales/`에 직접 만든 파일을 넣으면 언어 목록에 나타납니다. 새 언어는 풀 리퀘스트로 환영합니다. `python -m pytest tests/test_i18n.py`로 누락을 확인할 수 있습니다.

## 소스에서 실행

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m wanmonitor           # 또는: python app.py
python -m wanmonitor --demo    # 샘플 데이터, 라우터 불필요
python -m pytest               # 테스트 실행
```

릴리스 EXE: `build_release.ps1`, MSI: `build_msi.ps1`. git 태그 `v2.0.10`을 붙이면 GitHub Actions가 EXE를 빌드하고 체크섬과 함께 게시합니다.

## 다운로드 검증

파일의 SHA256 체크섬을 릴리스의 `SHA256SUMS.txt`와 비교하세요:

```powershell
Get-FileHash .\udm-wan-speed-monitor-2.0.10.exe -Algorithm SHA256
```

## 자매 프로젝트

[NightmareCatcher](https://github.com/maxxxxter/NightmareCatcher)는 여러 PC의 에이전트와 브라우저 대시보드로 집 전체 네트워크의 랙을 추적합니다. Speed Monitor는 늘 열어 두는 창이고, NightmareCatcher는 원인을 찾는 도구입니다.

## 라이선스

**GPL-3.0-or-later**, © [Radler Labs](https://radler-labs.de) (Marc Radler). 커뮤니티에서, 커뮤니티를 위해: 앱을 자유롭게 사용, 수정, 포크, 공유할 수 있습니다. 자신만의 버전을 배포한다면 그 소스도 GPL로 공개하고 제작자를 밝혀야 합니다. 1.x까지의 버전은 CC BY 4.0으로 공개되었으며 그대로 유지됩니다. Ubiquiti 공식 제품이 아닙니다.

---

<p align="center"><sub><a href="https://radler-labs.de">~/radler-labs</a> · // originals come in blue. copies come in green.</sub></p>

<!-- Looking for green? Hope springs eternal. 💙 -->
