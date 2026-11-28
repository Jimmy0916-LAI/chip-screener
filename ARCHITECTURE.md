# 籌碼雷達｜技術架構

## 程式架構

- 啟動器：程式啟動、關閉及週期管理。
- UI：畫面、圖表及使用者操作。
- 應用服務：API、任務調度及狀態管理。
- 量化核心：籌碼計算、選股、策略及回測。
- AI 服務：模型串接、分析及模擬交易。
- 資料服務：資料取得、驗證、轉換及快取。
- 版本管理：版本檢查、下載、更新及回退。

各模組獨立維護，透過明確介面溝通，避免交叉依賴及重複實作。

## 資料架構

- 程式與市場資料分離。
- 核定資料技術棧：Parquet+Zstd 保存大量歷史，DuckDB 按需查詢與分析，SQLite 管索引／交易型個人紀錄，JSON 管介面與策略設定；CSV／Parquet 交換。共享資料以 GitHub 資料倉為主，按資料類型、市場、年度及月份分片。具體技術契約見 [資料儲存與查詢](docs/technical/DATA_STORAGE.md)、[GitHub 資料倉](docs/technical/GITHUB_DATA_REPOSITORY.md)，只在相關批次按需讀取。
- 由統一資料服務選擇同一資料版本的已驗工作階段 RAM／合法個人分片／共享資料倉／合法來源，不跨版本靜默拼接或重複計數；私人分片不得上傳共享庫。
- 按需下載，限制記憶體、並行請求及暫存容量。
- 管理端驗證資料後上傳，普通使用者預設唯讀。
- 資料欄位及來源依 [DATA_SCHEMA.md](docs/DATA_SCHEMA.md)、[DATA_SOURCES.md](docs/DATA_SOURCES.md) 管理。
- 保留必要的離線啟動資料；個人持久資料集中 `resources/personal_data/`，市場歷史預設不落地，合法私人分點歷史及明確匯入內容例外，見 DATA_SCHEMA。

## 更新架構

- 正式版與測試版使用獨立發布通道。
- 程式依官方版本資訊檢查更新。
- 下載完整版本，驗證完整性後再切換。
- 保留固定啟動入口及上一可用版本。
- 更新失敗或健康檢查失敗時自動回退。
- 官方 main README 的唯一 Stable／Beta 標記表是更新指標；空通道使用 `—`，不得推定較高版本。解析及驗證失敗停止更新；通道切換及 Beta 發布須當批授權。
- ZIP、SHA256SUMS.txt、update-manifest.json 由同一受測提交建置；manifest 核對 schema、版號、提交、架構、資料相容範圍、ZIP URL、大小及 SHA-256，包內 resources/update-package.json 身分須一致。固定入口、使用者資料及版本槽位分離；只清理受控更新暫存與過期包。
- 可攜資料根由固定啟動入口解析，不依賴當前工作目錄或版本槽位。`resources/personal_data/` 為受保護資料根，發布包不攜帶真實個資，更新器不得覆蓋、刪除、遍歷外部連結或當成程式碼執行。更新採 staging、驗包、停止服務、鎖定寫入、可逆遷移、健康檢查、提交切換；失敗回復版本與相容資料。大型歷史優先保留原地，只備份受遷移影響的資料或索引，不每次複製全庫；舊版回退與個資 schema 相容性必須驗證。舊 AppData 及瀏覽器資料一次性遷移需預覽、校驗、保留來源至驗證成功；不得靜默丟失。手動升級可在兩版關閉時搬移完整資料夾，首次啟動驗版本與資料完整性。
- 建置入口 `desktop/package.py`，版本來源 `desktop/scripts/release_meta.json`；固定內嵌 Windows Python 及依賴雜湊。舊包缺 manifest 僅可手動遷移。三項交付須先驗證舊更新器相容過渡。

## 資源管理

- 關閉最後一個程式視窗後，停止所有相關背景服務並釋放資源。
- 臨時檔案使用完畢後清除。
- 不建立無必要的常駐服務或背景排程。

## 開發品質

- 單一職責、低耦合、高內聚。
- 共用功能統一實作，不重複建立。
- 集中管理設定、錯誤處理及版本資訊。
- 核心計算與外部服務分離，便於獨立測試。
- 重構以既有功能正常運作為前提。

## 獨立功能開發

- 採模組化單體：保留同一套程式及發布包，各功能具獨立入口、明確資料契約與測試。
- 功能不直接依賴主程式全域狀態、其他頁面或資料庫；透過傳入參數及共用服務介面取得所需資料。
- 沙盒使用固定測試資料及替代服務，不要求啟動完整主程式。計算核心、介面與外部資料存取分離。
- 接入主程式時只修改必要的功能註冊、路由或服務配接；單獨驗收與整合回歸皆須通過。
- 先試點一個小模組，保留現有建置及 EXE 交付方式；不一次搬移全部目錄或重寫主程式。
- 每個模組在權威架構文件或由其索引的對應技術指引記錄職責、公開介面、資料格式、可用時點、缺失處理與依賴；同一契約只有一個權威位置。先記錄 develop 基準 SHA 與既有測試，再用固定合成資料驗證獨立入口、輸入不變與重複結果，並以正式實作走現有呼叫端的整合回歸。
- 每個試點以可單獨回退的 PR 交付。合併前可關閉 PR。若合併後發現介面或既有行為回歸，從 develop 開回退 PR，反轉該批提交，重跑同一組獨立及整合測試。

### B06.0 策略引擎契約

`desktop/src/renderer/core/signal-engine.js` 負責根據呼叫端提供的證據判定集保、日線 MACD、突破前高及組合條件。它只使用標準 JavaScript 內建功能。行情擷取、週資料計算、時鐘讀取、設定儲存及畫面呈現由呼叫端負責。核心不得直接存取 DOM、網路、檔案、資料庫、使用者資料或應用程式全域狀態。

| 公開介面 | 資料與責任 |
|---|---|
| `DEFAULT_SIGNAL_STRATEGY`、`SIGNAL_LABELS` | 預設 `version: 1`、`mode: 'all'`、`enabled: ['tdcc']`、MACD 12／26／9、前高 20 日。標籤以 `tdcc`、`macd`、`breakout` 為鍵。 |
| `validateSignalStrategy(input)` | 省略參數時使用預設值。接收 `{version, mode, enabled, macd: {fast, slow, signal}, breakoutDays}`，回傳同欄位的新物件及獨立的 `enabled`、`macd`。接受版本 1、`all` 或 `any`、非空且不重複的已知條件。期間為整數，快線 2–60、慢線 3–120 且大於快線、訊號線 2–60、前高 2–120。無效設定會擲出例外，由呼叫端處理。 |
| `prepareSignalTime(sessions, asOf)` | 接收依日期遞增且不重複的交易日曆（`YYYY-MM-DD`）及含 `Z` 或 UTC 偏移的時間字串。回傳 `{sessions, sessionIndex, day, instant, asOf}`，其中 `instant` 為 Unix 毫秒，`sessions` 為原日曆參照。以台北時間 13:30 為收盤界線。時間無效或無已收盤交易日時，`sessionIndex` 為 `-1`、`day` 為空字串。 |
| `evaluateSignalStrategy(strategy, {weekly, prices, time})` | 傳入已驗證設定及上一步時點物件。可選 `weekly` 為帶有 `{pass, insufficient?, reason}` 的週引擎結果。可選 `prices` 為 `{fetched, bars}`，每根日 K 以 `[日期, 開, 高, 低, 收, ...]` 表示，OHLC 為有限數值。回傳 `{state, conditions, day, asOf}`，條件依啟用順序排列，每項為 `{id, state, reason, values}`。MACD 可判定時附 `{previousDif, previousDea, dif, dea}`，突破可判定時附 `{close, priorHigh}`，其餘 `values` 為 `null`。 |

- 週資料的公布時點由集保週引擎驗證，策略引擎直接採用其判定與原因。日 K 的 `fetched` 須含時區且不晚於 `asOf`。忽略評估交易日之後的日 K，從評估日往前取連續有效資料，遇缺漏、當日重複或無效 OHLC 即截斷。MACD 至少需要 `slow + signal` 根，突破需要當日加前 `breakoutDays` 根。時點、證據或長度不足時，受影響條件為 `unknown`，較短且資料充足的條件仍可判定。
- `pass` 表示資料充足且符合，`miss` 表示資料充足且未符合，`unknown` 表示缺少判定所需的資料或證據。`all` 中任一 `miss` 即為 `miss`，全數 `pass` 才為 `pass`。`any` 中任一 `pass` 即為 `pass`，全數 `miss` 才為 `miss`。其餘組合為 `unknown`。
- `desktop/scripts/build_dashboard.py` 將同一策略腳本依序載入正式 renderer，早於 `core/settings.js`、`pages/settings.js` 與 `pages/screen.js`。設定端驗證策略參數。篩選頁準備時點，將 `scan` 週結果與本機行情快取傳給引擎，再將三態映射至原列狀態。舊設定及只選集保時沿用週篩選入口。
- 獨立入口為 `node --test desktop/qa/signal-engine.test.cjs`。以固定交易日曆、日 K 與週結果在空白 VM 載入正式腳本。相同指令也驗證正式設定與篩選頁呼叫端。完整 renderer 回歸可由 `desktop/qa/v065_browser_checks.py` 的 `verify_signal_strategy` 執行 065-S01–04，涵蓋設定套用與重載、三態組合、行情缺失及 CSV 一致性。

## AI 友善擴充（分階段目標）

在既有模組化單體上逐步建立功能註冊／擴充點、版本化契約、最小模組範例與固定測試入口。每個功能清楚列出責任、檔案位置、資料輸入輸出、權限及依賴；使用正式共用服務，不複製核心。預設使用原始碼修改後獨立測試、整合、重建，不在未經審查的情況下動態執行任意外部程式。v1.0.0 公測後目標為可從乾淨原始碼建置及讓 AI 依文件新增一個獨立功能並通過回歸；開源授權及相依項由正式發布批次確認。
