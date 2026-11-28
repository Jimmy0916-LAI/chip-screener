# 籌碼雷達｜AI 開發入口

## 開工與續跑
1. 先讀本檔及工作分支 PROJECT_STATE.md 的版本鎖、批次索引、檢查點；只讀當前任務段。main 的導航狀態不是施工指令。
2. 核對 git status --short、git branch --show-current、git rev-parse HEAD、目標版本、產品基準 SHA/Tag、任務 ID、前置驗收及相關 PR。不一致、工作樹有未明變更或缺前置即停止，禁止覆蓋或自行改基準。
3. 只讀任務指定文件章節、程式入口和測試。先搜尋符號/ID，再展開必要上下文。禁止開工預讀全 repo、舊企劃、archive、完整 CI 日誌；擴讀記原因。入口與狀態摘要目標合計約 1500 tokens（估計，非模型配額保證）。
4. 一次只做一個已授權任務，依固定步驟執行。缺少技術決策或驗收門檻即 BLOCKED，交企劃補契約，不自行跳批、改方案、重構或新增功能。僅允許等價局部實作。
5. 每次實質變更、測試完成或中斷前更新 PROJECT_STATE 當前檢查點：完成步驟、產品/文件提交、測試結果/連結、阻塞及下一個唯一動作。提交後停止，不自動做下一批；重啟只補剩餘步驟。

## 權威文件（按需讀）
- PROJECT_STATE：當版唯一施工計畫、任務及進度；新版本重新規劃，禁止沿用舊版狀態。
- PRODUCT_SPEC：需求；ARCHITECTURE：技術契約；ACCEPTANCE：共用驗收 ID；docs/DECISIONS：已批准/待決事項；ROADMAP：跨版本方向，不授權施工。
- README：公開下載指標；docs/VERSION_INDEX：資產索引；docs/BUG_TRACKER：缺陷與關閉證據；docs/CHANGELOG：已交付變更。
- 同一事實只在權威處維護，其他文件引用；在同批核對受影響文件，矛盾未解決不得施工。歷史由 Git/PR/CI 保存，不累加活文件。
- 企劃秘書確認需求、拆批、編寫完整契約；總管執行；獨立驗收助理判定 PASS/FAIL/BLOCKED。Server CI 不等於 Windows 11 實機 PASS。
- 保護既有功能、使用者資料、JL/Android、歷史 refs；禁止強推、修改友方 repo、洩漏憑證、弱化安全、偽造測試。未經批准不變更公開通道、合併 main 或正式發布。外部資料必須具授權。