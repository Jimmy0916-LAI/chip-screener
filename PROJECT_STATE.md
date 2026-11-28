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
| B02.3 | 三項交付與指引 | 完整 ZIP 根目錄僅 EXE、使用指引.html、resources；舊版遷移及更新回退通過 | TODO |
| B03.1 | 資料倉 | 真實索引及授權分片可讀 | BLOCKED |
| B03.2 | 資料服務 | 按需讀取、RAM、錯誤與缺失處理 | TODO |
| B04.1 | 集保 | 歷史與固定案例對帳 | TODO |
| B04.2 | 名單 | 股票池及歷史涵蓋 | TODO |
| B04.3 | 行情 | 日 K 覆蓋及可用時點 | TODO |
| B04.4 | 全市場篩選 | 同窗計算與 CSV 一致 | TODO |
| B05.1 | SAVE | 拒寫、部分寫入、重開設定一致 | REVIEW |
| B05.2 | CSV | 日期、必填值、預覽及失敗保留原資料 | REVIEW |
| B05.3 | PEAK | 加入未來行情／股本不改歷史結果 | REVIEW |
| B05.4 | 券商分點 | 合法來源、當日／60 交易日覆蓋、對帳、續跑與容量 | BLOCKED |
| B05.5 | AI | 四家供應商、金鑰隔離、停用零外送、降級及純模擬 | REVIEW |
| B06.1 | 後端 | 路由與服務分離 | TODO |
| B06.2 | 前端 | 功能狀態、事件、UI、資料存取分離 | TODO |
| B06.3 | 資源 | 關窗後釋放程序及暫存 | TODO |
| B07 | 發布驗收 | 完整回歸、實機、批准 | TODO |

先完成 B01，再進行 B06.0；TLS 實機與資料倉受阻不阻止無依賴的沙盒開發。依賴未驗收不得接入或發布。

## 當前任務｜B01

- 負責：企劃秘書。六份核心文件已依所有者確認內容更新（6／6）；使用指引來源 desktop/assets/使用指引.html 已提交。下一步只整合未完成的舊台帳與路線圖、核對舊 PR 成果保留及文件一致性，再結束 B01。
- 不新增文件 PR；#18、#21 的歷史契約固定保存，清理後不得合併覆蓋新版規則。
- 文件整理不修改產品、下載指標或歷史分支。

## 下一批｜B06.0（試點規劃）

- 先以既有 signal-engine.js 與 signal-engine.test.cjs 確認獨立模組測試方式；不得改現有策略公式。
- 企劃釘定最小功能介面、測試資料、獨立入口、整合點及回退條件，再交總管施工。優先選擇不依賴真實網路或 UI 全域狀態的純計算。
- 現有測試入口：node --test desktop/qa/signal-engine.test.cjs。沙盒驗收與主程式接入驗收分開；本批不重寫 app.js 或 serve_local.py。
- 不擴大到所有模組；驗收後才按需複製成熟模式。

## 未完成及證據

- RC5 原 Windows 11 網路 TLS FAIL；RC7/8 Windows Server 證據已存在，實機待驗。沿用 PR #21 的 T01/T02 詳細契約（固定提交 9bf3cdc7e75094559b0034c52b62e94105c643d7），不重做無關 CI。
- B02.3 前置 B02.2：現有 RC7 更新器只允許 EXE 與 resources，禁止直接將三項包指定給不相容的舊更新器。先驗相容過渡版（保留舊包格式但支援固定指引檔名）或經批准的手動遷移；再驗三項新包、固定入口／離線修復複製指引、更新後指引版本一致及回退。僅放行指定 HTML 檔，保留安全解壓、SHA 與路徑檢查；不改公開下載指標。動態教學另案。
- 資料倉建庫 403、DR 原件缺失、歷史母體及日 K 覆蓋不足；參照既有 DATA_SCHEMA、DATA_SOURCES。
- UPD 歸 B02；SAVE/CSV/PEAK 歸 B05.1–3，已有開發端修復待複驗；COVER 歸 B04.2–3、LIFE 歸 B06.3（程序、埠、長跑及異常退出）、DOC 原件歸 B03.1。AI 真實付費 API 尚待驗。分點 2330/6261 各 60 交易日目標，授權及來源未決。
- 待決：公開分發權限與簽章、歷史公布證據、動態股票母體與 400–1,000 張互斥級距、成交成本及資料授權；不得以未確認假設發布。
- 後續方向（不授權施工）：v0.7.0 底峰與逐日回放、v0.8.0 多策略與可重現回測。新版本按需求重規劃，按需讀歷史契約；先保留舊估算及 A/B 行為。
- 歷史固定來源（僅相關任務讀）：[原版企劃](https://github.com/Jimmy0916-LAI/chip-screener/blob/2c4a29dcd1a075890313fd47602f63d887cc2b41/docs/VERSION_PLAN_20261127.md)、[v0.6.5 功能與驗收](https://github.com/Jimmy0916-LAI/chip-screener/blob/2c4a29dcd1a075890313fd47602f63d887cc2b41/docs/V065_SCOPE.md)、[缺陷台帳](https://github.com/Jimmy0916-LAI/chip-screener/blob/2c4a29dcd1a075890313fd47602f63d887cc2b41/docs/BUG_TRACKER.md)、[發布契約](https://github.com/Jimmy0916-LAI/chip-screener/blob/2c4a29dcd1a075890313fd47602f63d887cc2b41/docs/UPDATE_RELEASE.md)、[決策](https://github.com/Jimmy0916-LAI/chip-screener/blob/2c4a29dcd1a075890313fd47602f63d887cc2b41/docs/DECISIONS.md)、[版本索引](https://github.com/Jimmy0916-LAI/chip-screener/blob/2c4a29dcd1a075890313fd47602f63d887cc2b41/docs/VERSION_INDEX.md)、[歷史變更](https://github.com/Jimmy0916-LAI/chip-screener/blob/2c4a29dcd1a075890313fd47602f63d887cc2b41/docs/CHANGELOG.md)、[舊路線圖](https://github.com/Jimmy0916-LAI/chip-screener/blob/2c4a29dcd1a075890313fd47602f63d887cc2b41/ROADMAP.md)。新規格優先；未結案的舊測試不得省略。
- 證據：PR #15（RC4）、PR #19（RC7/8）、PR #21（任務契約）；Git 保存歷史。
- 檢查點：README 與產品規格已同步 main/develop；指引來源提交 365cffbf241985ff8b1348d5612185ad1b04d434。完整 SOP 仍獨立存放。未改封裝或更新器，未執行產品測試，未變更 RC4 下載指標。下一步：B01 文件收尾。
