# 資料儲存與查詢技術指引

狀態：2026-11-29 已核定技術棧；參數、封裝、效能與資料遷移待 B02.4／B03.0 實測。僅相關批次按需讀取。本檔不代表功能已完成；資料語義以 ../DATA_SCHEMA.md、授權以 ../DATA_SOURCES.md 為準。

## 1. 技術分工與邊界

- 大量歷史（分點、集保、日 K）使用 Apache Parquet + Zstd；以不可變分片為基礎，不把全市場逐筆資料塞入 SQLite。
- DuckDB 嵌入式分析引擎，預設工作階段記憶體連線，直接查詢選定 Parquet（必要時經受控暫存）；按日期、股票、欄位裁剪，SQL 參數化，結果分頁／聚合，不整庫複製為 .duckdb。只使用共用資料服務，UI、AI 不直接執行任意 SQL 或讀外部路徑。
- SQLite 兩種責任分離：可重建 catalog/index.sqlite 與不可重建 personal.sqlite（自選、個人交易紀錄）；JSON 保存介面、具名策略及 schema 版本，原子寫入、驗格式、保留恢復資料；不得雙寫同一權威內容。個人交易紀錄不等於券商真實成交或自動交易。
- CSV、Parquet 作資料交換，匯入經相同驗證／去重管線；匯出保留版本、來源、日期、單位與授權（必要時附 manifest），禁止匯出金鑰或無權散布的內容。匯入資料不可自動執行。
- 保留既有資料 adapter 與已驗公式，逐步替換儲存及查詢層，不先重寫 UI、策略或計算引擎。鎖定依賴與 Windows x64 可重建封裝，DuckDB 擴充若需使用，固定相容版本與雜湊、離線隨包可用，不依賴執行時任意下載擴充。

## 2. 可攜目錄

唯一根 `resources/personal_data/`，先前 `resources/Personal Data/` 為被取代的暫名；實作需識別舊路徑及原 AppData／瀏覽器儲存，兩者同時存在時停止並明示解決衝突，不靜默合併或覆蓋。以下為核定職責、候選內部檔名（施工可在契約中細化）：

```text
resources/
  personal_data/
    manifest.json             # 根 schema 與遷移狀態
    settings/                 # UI JSON
    strategies/               # 具名策略 JSON
    personal.sqlite           # 自選、個人交易紀錄
    imports/                  # 合法自有匯入
    research/                 # 個人研究成果
    broker-history/           # 合法私人分點 Parquet
      manifest.json           # 有效分片、版本
      index.sqlite            # 可重建索引
  [其他程式資源及受控工作暫存]
```

資料根與版本槽位分離；程式移植前關閉所有寫入者並完成 SQLite checkpoint／關閉連線，或由程式使用一致性備份 API；不得只複製開啟中的 .sqlite 而遺漏 WAL。移植及更新前驗資料版本，個資 SQLite 以備份與可逆 schema migration 保護，索引可重建而不可重建個資不可丟棄。資料根之外不持久保存市場歷史／個人資料。金鑰保護、換機再授權及系統暫存例外見 ARCHITECTURE。對私人資料、暫存、憑證設 Git/封裝排除及發布檢查；禁止追蹤 junction／symlink 越界。

## 3. 分片、增量與一致性

- 預設以 dataset/market/year/month 分區（例：daily_k/TWSE/2026/11/part-<id>.parquet），集保量小可先合併較長期間；單月過大再依實測拆分，避免每股每日一個小檔。候選排序依主要查詢模式比較 instrument_id,date 及 date,instrument_id；分點資料另含 broker_id、交易範圍及價格粒度。分點日彙總與逐價明細是不同資料集。
- Parquet 不原地追加至既有檔尾：新資料寫新 part，驗 schema、主鍵、來源、行數、單位、對帳、SHA-256，再發布版本化 manifest，索引以交易更新；資料檔、SQLite 與 manifest 不具跨檔原子交易，必須以持久操作日誌、staging、原子 manifest 切換／恢復程序驗證崩潰安全。以唯一已提交 manifest 為有效資料集；未被引用檔不得算有效，索引版本不符即重建／拒查。保留修訂與歷史快照，不直接覆寫原件。
- 定期 compaction 合併小 part，僅重寫受影響分區；驗舊新邏輯資料一致、去重及修訂規則後切換 manifest，讀者持有舊版本時不刪舊分片；不重寫全歷史。資料鍵、歷史公布與可用時點依 DATA_SCHEMA；缺資料、停牌、零成交分開。
- 原始來源證據／標準化／衍生資料分層；保留原始雜湊、解析版本、資料版本、交易日、可用時點與修訂。不得因 Parquet 壓縮而丟失必要精度、時間或歷史證據。使用者授權及容量限制適用所有原件和備份。

## 4. 記憶體、暫存與安全

DuckDB 的 memory_limit 並非全程序 RSS 硬上限。限制 threads、memory_limit、max_temp_directory_size、並行查詢、結果大小與請求重試；temp_directory、擴充、HTTP 暫存指向安裝目錄受控可清理位置，無空間時明示拒絕，取消／關窗／異常重開清除工作暫存（不刪私人資料）。小查詢避免落地，大查詢允許有界 spill，不宣稱全程 RAM。無權限或不可寫時不靜默改存 C 槽。驗 Windows 11 實機 RSS、CPU、磁碟尖峰與釋放。

## 5. B03.0 基準測試與決策門檻

採合法真實樣本：集保代表週（含已驗固定案例）、全市場單日及多月日 K、分點上市 2330／上櫃 6261 目標各 60 交易日；分點來源未授權或不足時列 BLOCKED，先完成其他資料集，不使用合成樣本冒充實測。合成資料只測邊界及恢復。

- 對同一標準化資料比較 CSV 原始／壓縮基準與 Parquet Zstd 候選（例如級別 1/3/6、row group 64K/128K/256K rows、分片約 16/64/128 MiB；實際值僅候選，低於分片大小的資料不強填）。同一硬體與版本重複量測，報中位與 P95、冷暖條件、行數、壓縮大小及比率、寫入／合併耗時、整程序 RSS、尖峰暫存、封裝增加量。
- 查詢案例：單股 1/6/12 月、指定日全市場、分點期間淨買賣、跨年月多股、全市場策略篩選、缺漏／修訂及歷史截至時點。比較 SQLite 索引篩片前後及 DuckDB 直接讀取；驗結果與原資料獨立對帳。
- 故障案例：重複增量、寫入中斷、manifest 切換中斷、索引遺失／損壞、異常資料格式、磁碟不足、同時查詢／compaction、重開及索引重建；備份、搬移、版本升級／回退。
- 報告採用參數、效能瓶頸、資料覆蓋、分片與依賴版本及固定證據；驗收後將採用值與實際測試入口補入本指引，不另複製一份新版企劃。B03.0 不部署全量資料、不修改策略公式。分點仍為 v0.6.6；不得為此阻塞已合法可測的集保、日 K。

參考：[DuckDB Parquet](https://duckdb.org/docs/stable/data/parquet/overview)、[Parquet tips](https://duckdb.org/docs/current/data/parquet/tips)、[partitioned writes](https://duckdb.org/docs/stable/data/partitioning/partitioned_writes)、[memory limits](https://duckdb.org/docs/current/operations_manual/limits)、[SQLite WAL](https://sqlite.org/wal.html)、[SQLite Backup API](https://sqlite.org/backup.html)。

## B02.4 個人資料沙盒契約（REVIEW）

### 遷移來源

| 舊版實際儲存 | 沙盒入口 |
|---|---|
| renderer `chipscr_settings`、`chipscr_applied`、`chipscr_draft`、`chipscr_presets` | 讀取既有 origin 的原始字串。合併設定優先，拆分鍵補缺。保留策略物件與具名策略順序，缺省值在接入時仍由既有 renderer 驗證與補齊。 |
| renderer `chipscr_featured_case`、`chipscr_market_mode`、`chipscr_snapshot` | 前兩者進 `settings/ui.json`，手動集保快照按日進 `imports/`，保存原有證據與未知觀測時點。 |
| `%LOCALAPPDATA%/ChipScreener/user-v1/watchlists.json` | SQLite 保存自選資料夾、順序、標的、持股估算欄位及自動名單。 |
| AppData 下 `paper-trading-v1/index.json` 與 `slots/*.json` | SQLite 保存原存檔順序、活動存檔、帳戶狀態及歷史。交易按存檔／交易 ID 分列，保留順序及 TW／US 原始數值。資料來源是模擬交易。 |
| AppData 下 `user-v1/` 的 AI、晨報、頻道及更新 JSON 設定 | 只讀已知的非憑證設定檔。晨報、頻道、自選分析的 JSON 成果進 `research/`。市場報價快取、衍生 Markdown、舊更新槽位與憑證檔保留在舊來源供核對。 |

舊資料來源由呼叫端明確傳入 AppData 的 `ChipScreener` 路徑及同一瀏覽器 origin 的鍵值。先停止舊服務與排程，`preview_legacy` 提供數量及 SHA-256。取得同意後以該 SHA 呼叫 `initialize`，重掃來源並檢查文件、索引／存檔配對及重複鍵。遷移從未改寫舊檔或清空瀏覽器資料。相同已完成來源可重試，已有獨立可攜資料、來源改變、無法辨認的舊根或多個來源同時具有權威資料時會停止。舊 `resources/Personal Data/` 若採已知 AppData 目錄結構可預覽。其他結構須先確認格式及解決衝突。

### 統一入口與恢復

`desktop/sandbox/personal_data/store.py` 的 `PersonalStore(install_root)` 要求固定安裝根。相對於該路徑，資料唯一根為 `resources/personal_data/`。宣告的 `store/` 子目錄將核心檔案一次發布，避免部分遷移對外可見。

```text
resources/personal_data/
  store/
    manifest.json
    backup-owner.json           # 首次建立 SQLite 備份時產生
    settings/
    strategies/config.json
    personal.sqlite
    imports/
    research/
  backups/personal.sqlite
  broker-history/
```

- `initialize`／`check` 驗 manifest、SQLite 格式及完整性和 JSON 文件。遷移以獨占鎖及原子獨占建立的意圖檔 `.migration-<交易ID>-<核准SHA>` 認領同 ID 的 `.pending-<交易ID>/`。先記錄意圖再建目錄，使本次建立的空暫存也可續跑。逐檔驗核准內容，未完成檔只接受對應內容的精確位元組前綴。SQLite 先在記憶體組成並驗證，再暫存為完整檔案，避免留下無法判定的 SQLite 日誌。完成後原子改名為 `store/`，再清理意圖檔。來源改變、未知暫存、資料目錄連結、junction、管理檔硬連結及未知版本會拒絕。無意圖的舊暫存須具可核對的已提交或完整待替換 manifest 及內容。安裝路徑不可寫會回傳錯誤。
- `read_document`／`write_document`／`restore_document` 管理設定、策略及受控 ID 的 JSON 匯入／研究文件。缺文件回傳空值，損壞需明確復原。文件封套以種類、版本、SHA-256 驗證，更新前保有上一個有效 `.bak`。已套用、草稿及具名策略共用單一交易單位。寫入採同目錄暫存、flush/fsync 及原子替換。
- `read_watchlist`／`write_watchlist`、`read_paper`／`write_paper` 用標準 SQLite 交易、外鍵與獨占操作鎖維持一致性。每個呼叫結束即關閉連線，採 rollback journal。備份使用 SQLite Backup API，驗證後才替換備份或還原核心 DB。寫入單位為完整收藏夾或完整模擬交易集合。接入端應保留既有的讀改寫鎖。主機 I/O 回報不明時須重新開啟查核結果。
- SQLite 開檔前唯讀檢查檔頭的日誌模式版本，WAL 即使 checkpoint 後沒有附屬檔也會拒絕。還原前驗證目前資料的格式、application ID、schema 及完整性。明確缺檔可由驗證過的備份補回。拒讀、未知或不相容格式、狀態不明的日誌都須停止。確認相容資料庫確實損壞時，先保全原始位元組及可確認為非作用中的 rollback journal，逐檔核對 SHA-256 並記入 `backups/recovery-*/manifest.json`，再替換現行資料庫。
- 既有備份也須唯讀驗格式、application ID、完整 schema、日誌及完整性，另比對 `backup-owner.json` 與備份 SQLite 內的資料根識別。只在完整備份已驗證及同步、既有目的地仍相符時原子替換。中斷、拒寫或所有權不明時保留舊檔。舊沙盒無識別備份保留供人工釐清；移動整個資料根時一併移動識別。還原僅採用驗證屬於該根的備份，並在暫存中移除備份專屬識別後才發布核心資料庫。
- 備份與還原以各 SQLite／JSON 儲存單位為界。搬移整個資料根前須關閉舊版、新版、服務與排程。相容範圍為 schema 1，未知格式拒讀或拒絕覆寫。程式槽位切換共用相容資料根。若未來變更 schema，升級前應為所有受影響的檔案建立一致備份，再實作可逆遷移。沙盒只備份指定核心檔位，`broker-history/` 保留原位。
- 模組未提供金鑰寫入、匯入或匯出入口，並拒絕已知憑證欄位。舊 AI DPAPI 密文及舊版可能存在的明文秘密皆跳過。接入端須使用獨立的 Windows 帳戶保護或系統憑證服務並在需要時重新授權。呼叫端須把憑證與一般自由文字隔離。一般資料根、驗收資料與憑證不得進產品封裝及 Git。

### 最小重現與接入

在 checkout 根目錄執行。保留原 23 項沙盒測試，並擴充 F04–F05 回歸。涵蓋中文與空格、實際拒寫、跨程序鎖、SQLite／JSON 寫入中斷、遷移中斷、版本拒絕、搬移及模擬程式槽位回退。64 MiB 分點替身搬移後檔案身分、大小與時間一致，資料庫備份與回退皆未複製它。可加 `-k test_f0` 只執行缺陷案例。續跑遇 SQLite 暫存與目前 runtime 產生的映像不同時會保留暫存並拒絕，應保留原核准資料及相同 runtime。程序中斷結果尚未涵蓋實機斷電、非合作寫入者或任意第三方檔案系統行為。

```sh
python -B -m unittest discover -s desktop/qa -p personal_data_test.py -v
```

Windows 可將環境變數 `B024_TEST_TEMP` 指向非 C 槽可寫目錄，再執行同一指令。PR 的 Windows 沙盒工作使用原生非 C 槽或映射磁碟代號。Windows 11 實機 ACL、DPAPI 重新授權、跨實體磁碟、斷電與正式安裝包仍待驗。

1. 由固定啟動器傳入安裝根。停舊寫入端、讀取既有 browser origin，預覽與批准後遷移，對帳設定、自選、模擬交易及匯入。只有成功完成切換後才停止舊路徑寫入。可重建的市場快取與另有格式的個人匯入應在配接回歸逐一盤點。
2. 配接 renderer 與既有 providers 的讀寫入口。沿用現有策略與交易驗證，在 UI 回顯拒寫、損壞和版本拒絕。完成 Windows 本機回歸後才安排 B02.2／B02.3 接入及切換保護。
3. 正式更新器切換程式槽位時須保留唯一根，確認 schema 後只備份受遷移影響的 SQLite／JSON。沙盒 PR 可在合併前關閉或於 develop 另提回退 PR。接入後若要回舊程式，先核對資料格式與備份，保留已遷移資料供對帳。舊來源在切換驗證前保留。
