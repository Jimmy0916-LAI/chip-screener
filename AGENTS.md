# 籌碼雷達｜AI 開發規則

- 開工讀本檔及 origin/develop 的 PROJECT_STATE.md 摘要與當前任務；核對版本、分支、基準 SHA、批次與前置驗收，不符即停止。
- 新版本依確認需求重新規劃狀態；一次只做一個小批次，只讀必要規格、模組及測試。
- 優先獨立開發、驗收，再接入主程式；沿用有效程式，不任意重構或擴大範圍。
- 企劃、開發與獨立驗收分工；驗收依 ACCEPTANCE.md，缺必要契約則停止。
- 完成或中斷時核對遠端、提交檢查點並更新 origin/develop 的 PROJECT_STATE.md；續跑不重做有效成果，不覆蓋他人進度。
- 維護既有權威文件，歷史由 Git 保存。保護功能、資料、協作者及歷史版本；禁止洩漏憑證、弱化安全及偽造結果。
- 未驗收不得宣稱完成；未經批准不得合併正式主線或發布。

## 技術指引（按需閱讀，不是開工必讀全集）

| 任務涉及 | 只加讀對應技術文件 |
|---|---|
| 個人資料、SQLite/JSON、Parquet/Zstd、DuckDB、資料匯入匯出、查詢效能、B02.4／B03.0／B03.2／B04／B05.4 | [docs/technical/DATA_STORAGE.md](docs/technical/DATA_STORAGE.md) 的相關章節；資料語義另看 DATA_SCHEMA |
| 共享資料 repo、索引、分片發布、遠端讀取、權限與補缺、B03.0／B03.1／B03.2 | [docs/technical/GITHUB_DATA_REPOSITORY.md](docs/technical/GITHUB_DATA_REPOSITORY.md) 的相關章節；來源授權另看 DATA_SOURCES |
| 歷史回補、集保、日行情或重用外部資料工程模組 | [skills/chip-screener-external-data/SKILL.md](skills/chip-screener-external-data/SKILL.md)，依 [DATA_SOURCES.md](docs/DATA_SOURCES.md) 選 01／04／05；只查當前相關資源 |

技術指引保存已核定做法、取捨、待測參數、契約及可重現證據入口。新增跨批次重用技術時才新增對應指引，更新此索引；不按版本複製文件，不把過期方案當現行契約。PRODUCT_SPEC 管產品範圍，ARCHITECTURE 管系統邊界，PROJECT_STATE 管進度，ACCEPTANCE 管驗收，技術指引管實作細節；有衝突先釐清並修正權威來源。已驗參數與候選參數必須分開，證據留固定提交／測試路徑。
