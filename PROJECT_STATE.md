# 籌碼雷達｜專案狀態

## 版本鎖

- 目標：v0.6.5；整合／唯一即時狀態分支：develop。
- RC6 基準：d155578950b9e21ed437c39861f9544468782bff。
- 修復候選：RC7；隔離跨版目標：RC8；修復工作線 fix/p0-upd-tls，產品提交 7a1e87d6bbf9be20b4d9861d4424163714dd103a（PR #19，未合併）。
- 公開測試入口仍 RC4；正式版尚未發布。v0.7.0 暫停。
- 版本目標：減少開發範圍與文件負擔、建立可獨立開發的功能模組、修復更新及資料主流程。
- 狀態：TODO 待做、WIP 施工、REVIEW 待獨立驗收、PASS 通過、FAIL 未通過、BLOCKED 受阻。

## 批次計畫

| ID | 任務 | 驗收 | 狀態 |
|---|---|---|---|
| B01 | 文件統一 | 單一狀態、權威文件精簡、無衝突 | WIP |
| B06.0 | 獨立模組試點 | 不啟動主程式即可測試、接入後無回歸 | TODO |
| B02.1 | TLS／啟動 | 原 Windows 11 網路 RC7 正常 | REVIEW |
| B02.2 | 更新 | RC7→RC8、固定入口、失敗回退 | TODO |
| B03.1 | 資料倉 | 真實索引及授權分片可讀 | BLOCKED |
| B03.2 | 資料服務 | 按需讀取、RAM、錯誤與缺失處理 | TODO |
| B04.1 | 集保 | 歷史與固定案例對帳 | TODO |
| B04.2 | 名單 | 股票池及歷史涵蓋 | TODO |
| B04.3 | 行情 | 日 K 覆蓋及可用時點 | TODO |
| B04.4 | 全市場篩選 | 同窗計算與 CSV 一致 | TODO |
| B05 | 缺陷 | SAVE、CSV、PEAK、COVER、LIFE 分項回歸 | REVIEW |
| B06.1 | 後端 | 路由與服務分離 | TODO |
| B06.2 | 前端 | 功能狀態、事件、UI、資料存取分離 | TODO |
| B06.3 | 資源 | 關窗後釋放程序及暫存 | TODO |
| B07 | 發布驗收 | 完整回歸、實機、批准 | TODO |

先完成 B01，再進行 B06.0；TLS 實機與資料倉受阻不阻止無依賴的沙盒開發。依賴未驗收不得接入或發布。

## 當前任務｜B01

- 負責：企劃秘書。AGENTS、PRODUCT_SPEC、ARCHITECTURE、PROJECT_STATE、ACCEPTANCE 已整理（5／6）。下一步審查 README，整合舊台帳及路線圖。
- 不新增文件 PR；#18、#21 為既有審查草稿，不直接合併覆蓋新版規則。
- 文件整理不修改產品、下載指標或歷史分支。

## 下一批｜B06.0（試點規劃）

- 先以既有 signal-engine.js 與 signal-engine.test.cjs 確認獨立模組測試方式；不得改現有策略公式。
- 企劃釘定最小功能介面、測試資料、獨立入口、整合點及回退條件，再交總管施工。優先選擇不依賴真實網路或 UI 全域狀態的純計算。
- 現有測試入口：node --test desktop/qa/signal-engine.test.cjs。沙盒驗收與主程式接入驗收分開；本批不重寫 app.js 或 serve_local.py。
- 不擴大到所有模組；驗收後才按需複製成熟模式。

## 未完成及證據

- RC5 原 Windows 11 網路 TLS FAIL；RC7/8 Windows Server 證據已存在，實機待驗。沿用 PR #21 的 T01/T02 詳細契約（固定提交 9bf3cdc7e75094559b0034c52b62e94105c643d7），不重做無關 CI。
- 資料倉建庫 403、DR 原件缺失、歷史母體及日 K 覆蓋不足；參照既有 DATA_SCHEMA、DATA_SOURCES。
- SAVE/CSV/PEAK 已有開發修復證據但仍需核對候選；COVER/LIFE 仍有缺口。舊缺陷台帳在整合完成前保留。
- 證據：PR #15（RC4）、PR #19（RC7/8）、PR #21（任務契約）；Git 保存歷史。
- 檢查點：AGENTS／ACCEPTANCE 精簡完成；完整 SOP 為獨立角色 Skill，不存入 Repo。既有驗收 ID 與固定案例由 ACCEPTANCE 的固定提交連結保留。本次未執行產品測試。下一步審查 README.md。
