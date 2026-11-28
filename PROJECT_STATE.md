# PROJECT_STATE｜v0.6.5
## 版本鎖／續跑（必讀）
- 更新：2026-11-28 台北時間；目標系列 v0.6.5，v0.7.0 暫停。
- 本檔為 docs/v065-task-contract 審查稿，整合至 fix/p0-upd-tls 後才作該工作線施工狀態；不得在文件分支修改產品。
- 工作線 fix/p0-upd-tls；查核基準 PR #19 head `7a1e87d6bbf9be20b4d9861d4424163714dd103a`；develop 基準 `226223797ec8d9e8a1e037c2732fbc1148cd9cc1`。文件提交不改產品 Tag。
- RC7 為修復候選；RC8 僅隔離跨版目標；資產及 SHA 見 [版本索引](docs/VERSION_INDEX.md)。公開 Beta 仍 RC4、Stable 無，README 通道格式待 #18，禁止自動改指。
- 當前任務 V065-T01；下一動作：原 Windows 11 同帳號同網路下載 RC7 並核對 SHA。無實機即 BLOCKED。不修改產品。
- TODO 未開始 / WIP 執行 / REVIEW 開發端完成待獨立驗收 / PASS 指定門檻通過 / FAIL 未通過 / BLOCKED 缺前置；不得把開發端 PASS 當整體 PASS。

## 批次索引
| ID | 狀態 | 結果／前置 |
| --- | --- | --- |
| R01 文件 | REVIEW | #18 及本契約待審 |
| R02–R03 整合／更新 | REVIEW | develop、RC5→RC6 隔離跨版與回退已有證據 |
| R04 實機 | FAIL（RC5） | TLS 失敗；RC7/8 開發測試完成 |
| D01–D04 資料中心 | BLOCKED | 骨架與官源測試完成；建庫 403、DR 原文缺失 |
| V065-T01 原網路 RC7 | TODO | 唯一當前驗收 |
| V065-T02 隔離跨版與回歸 | TODO | T01 PASS |
| V065-T03 資料中心補缺 | BLOCKED | 建庫授權與 DR 原件 |
| V065-T04 交付審查 | TODO | T01/T02 通過，必要缺口結案或明確接受 |
| V065-T05 公開切換 | BLOCKED | T04 PASS 且所有者明確批准 |

## 已有證據（無需重跑）
- RC4 全市場固定窗口：[CI](https://github.com/Jimmy0916-LAI/chip-screener/actions/runs/46067740266)；[歷史狀態](docs/archive/main-20261128/PROJECT_STATE.md)。
- RC5/6 開發、跨版、回退、官源、RAM、設定與 CSV 修復：[工程紀錄](docs/evidence/rc5/engineering.md)；RC5 Windows 11 TLS FAIL。
- RC7/8 原生信任鏈、未信任 CA/錯主機拒絕、官源、離線修復、跨版與回退：[P0 證據](docs/evidence/p0-upd-tls/README.md)。
- 未完成：原 Windows 11 網路、真實斷電/磁碟耗盡、長跑、資料倉與歷史覆蓋、DR 原文。

## V065-T01｜原 Windows 11 憑證修復（獨立驗收）
**目的**：同一失敗環境驗證 RC7，不重做 Server 測試。
**讀取**：docs/evidence/p0-upd-tls/README.md 的「一次性離線修復」「驗收方式」「交付候選」；ACCEPTANCE.md U05/U07/U09/U11、PROC-01～03。
**範圍**：下載、測試、證據及狀態。禁止改產品、關閉 TLS 驗證、改 CA/代理、改公開通道或刪舊資料。
1. 下載 RC7 完整 ZIP、SHA256SUMS，PowerShell Get-FileHash -Algorithm SHA256 核對版本索引；不符即 FAIL。
2. 記錄 Windows 11 版號、原帳號/網路、設定/自選/策略及固定入口，備份測試資料。若原 RC5 尚可用，重現檢查更新錯誤並留圖；不為重現而破壞現有資料。
3. 舊版停止本機服務，完整解壓 RC7 至新資料夾，保留 resources；雙擊 EXE、確認離線修復，核對版號、原入口與設定。
4. 同網路檢查 GitHub 更新及集保/TWSE/TPEx 官源；區別 TLS、HTTP 403/404 與通道未配置。
5. 關最後窗核對 PID/埠退出，再由原入口開啟 RC7。
**PASS**：校驗、遷移、原入口、設定、官源成功；GitHub HTTPS 無憑證錯誤。通道未配置要明示，不能宣稱公開更新可用。TLS/資料退化 FAIL，附主機、代理存在、驗證代碼；無實機或必要資產 BLOCKED。
**交付與停止**：同一 ZIP SHA、每步預期/實際、截圖/日誌、環境、獨立結論。更新檢查點後停止。FAIL 交企劃新增單一修復契約，不跳 T02。

## V065-T02｜隔離跨版與 Windows 11 回歸（獨立驗收）
前置 T01 PASS。讀 P0 驗收說明、docs/evidence/rc5/independent-acceptance.md 雙通道/實機章、ACCEPTANCE U01–U12/REG/PROC。禁止改公開 README、測試包、原使用者設定。
1. 核對 RC7/RC8 ZIP、manifest、Tag/hash；隔離 README 指定 RC7，確認不追較高 RC8。
2. 只改隔離 Beta 連結至 RC8，由 UI 按鈕完成下載、驗證、停止、健康、固定入口重開。
3. 隔離副本測受控健康失敗自動恢復及確認後手動回退。
4. 驗七頁、2330 固定窗、1,985 母體 CSV/同窗 A/B、日 K、自選/策略/AI、乾淨離線、官源與關窗。
5. 隔離環境測中斷、容量、不安全包；真斷電、磁碟耗盡與長跑若無安全環境則 BLOCKED。
交付逐項驗收矩陣、環境及證據。所有適用項實測通過才 PASS；未發 Stable 相關項 BLOCKED，不能冒充通過。任何回歸 FAIL，更新狀態即停止。

## V065-T03｜資料中心補缺
前置：管理者提供兩庫建立/合法上傳權限與 DR 原件；企劃釘定原件版本、資料授權及容量上限，缺任一即 BLOCKED。
讀 ARCHITECTURE 資料架構、docs/DATA_SCHEMA.md、docs/DATA_SOURCES.md、docs/DECISIONS.md 資料條款、data-repository-skeleton/README.md、ACCEPTANCE NET/DR。
1. 依既有命名 chip-screener-data、chip-screener-data-2026 建立索引與年度倉。
2. 用既有工具先驗 schema/hash/授權，發單一合法集保分片，再更新索引。
3. 普通唯讀客戶端驗按需、跨年月、RAM 去重、錯 hash/缺檔/404、離線及磁碟增量，保留舊資料與個人設定。
4. 執行 python -B desktop/qa/data_repository_test.py、NET-01～10 與原件 DR 逐項驗收，記覆蓋/缺口。
禁止大規模歷史回補、分點上傳、普通用戶寫權、硬編金鑰、改永久快取政策。共享分片可讀且契約通過才 PASS；骨架不等於真實資料庫上線。交付證據後停止。

## V065-T04｜整合與交付審查
前置 T01/T02 PASS；T03 是否納入須由所有者決定；必要安全/資料缺口有獨立結論。讀任務結果、ACCEPTANCE DOC/U12、README 通道段、版本索引。
1. 核對 #18/#19 head/base，提出整合 PR，避免重複套用歷史堆疊。
2. 驗文件相對連結、版本/Tag/manifest/ZIP SHA/metadata、驗收 ID、固定下載入口及無新獨立 HTML 成品。
3. 提交候選、實機矩陣與未決條款供所有者審查。
禁止改正式通道、合併 main。PASS 只代表證據完整，不是發布批准；提交後停止。

## V065-T05｜公開通道切換
前置 T04 PASS 且所有者明確指定通道及 Tag。讀 README 通道段、docs/DECISIONS 更新條款、ACCEPTANCE U01–03/U12。
僅於審查 PR 修改唯一指定官方 ZIP 連結及說明；其他候選不得成自動目標。驗官方 README 解析、manifest/hash/版本及實際下載。不一致 FAIL，保持原指標。Stable 和 main 產品合併另需批准；完成即停止。

## 當前檢查點
- 文件規劃與現況盤點；本輪無產品修改或新增實機測試。
- 下一動作：T01 步驟 1；實機不可用則 BLOCKED。
- 新版本先用獨立版本企劃 Skill，重新建立當版狀態，不累加歷史。
