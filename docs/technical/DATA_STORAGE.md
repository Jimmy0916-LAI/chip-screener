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

## 6. B03.0 沙盒結果（REVIEW）

### 樣本與資料品質

- **01 集保**採 wirelessr 固定提交 `ca7c30917ec8002e5e93e18da631e1914249e472` 的 2026-04-30、11-13、11-20、11-27。278,103 級距列，16,359 個代號／週組合全部通過 1–17 級、戶數及股數分母對帳。11-20 的 2330 再以專案凍結官源樣本比對分母和各累計級距，所有欄位一致。歷史發布時點保留未證。資料適用政府資料開放授權第 1 版，須標示原始提供者與歸檔來源。[原始資料](https://data.gov.tw/dataset/11452) [授權](https://data.gov.tw/license) [固定歸檔](https://github.com/wirelessr/tdcc-opendata-archive/tree/ca7c30917ec8002e5e93e18da631e1914249e472/snapshots/2026)
- **04 長期行情**核對固定提交 `c8769b175bd209cc5173dad02019827d41ea0791`、Release `309750073`。來源為 TWSE MI_INDEX 與 TPEx OTC，README 有自訂代號及名稱篩選。程式與金融資料使用授權未確認，因此本輪未取用附件內容，04 的實際歷史涵蓋與品質仍待核。[固定 README](https://github.com/yukishirotsubasa/tw-stock-data-release/tree/c8769b175bd209cc5173dad02019827d41ea0791) [Release](https://github.com/yukishirotsubasa/tw-stock-data-release/releases/tag/daily-close-csv)
- **行情替代樣本**唯讀採 13 份已固定 SHA 的 CODEX 歸檔，逐一查核取數程式。TWSE 使用官方 `STOCK_DAY_ALL`，TPEx 使用官方開放資料目錄連結的收盤 CSV。統計採來源市場的實際交易日。TWSE 09-15 至 11-26 共 13 日、17,270 列，TPEx 09-16 至 11-27 共 13 日、13,125 列，合計 25 個不同交易日、30,395 列。兩市歸檔分市場的列數與自報列數一致。以個股／ETF 類代號篩樣本，排除 790 列，隔離 44 列無效數值，保留 313 列 OHLC 缺失。此為間隔抽樣，歷史母體、停牌、復權口徑、修訂及發布時點均待證。[TWSE 官方資料](https://data.gov.tw/dataset/11549) [TPEx 官方資料](https://data.gov.tw/dataset/11371) [固定樣本清單](../../desktop/qa/storage_pilot/sources.json)
- **TPEx 成交量對帳未通過。** 11-27 與官方 OpenAPI 對帳，1,014 個共同代號的 OHLC 全部一致，成交股數只有 74 個一致。歸檔成交股數均為 1,000 的倍數，成交範圍仍須查證。沙盒保留 `volume_scope`，只用各來源既有值測儲存與查詢成本。11-27 官方 TWSE 另確認 1,341 筆有效樣本，歸檔 TWSE 最近一期為 11-26。[對帳證據](../../desktop/qa/storage_pilot/evidence.json)
- **分點 BLOCKED**。2330／6261 各 60 交易日的合法代表樣本尚未取得，留待 v0.6.6。

### 量測與候選設定

Linux x86-64（Xeon Platinum 8573C，3 vCPU），Python 3.12.14、DuckDB 1.4.4、SQLite 3.53.1。DuckDB 1 thread、`memory_limit=128MiB`、暫存上限 64 MiB。新連線 7 次、暖連線 15 次，新連線保留 OS 快取。完整 P50／P95、檔數、寫入與 RSS 開發端量測見 [evidence.json](../../desktop/qa/storage_pilot/evidence.json)。

| 資料 | CSV（B） | CSV+gzip 6（B） | Parquet+Zstd 3（B） | Parquet 占原 CSV／gzip | 程序尖峰 RSS |
|---|---:|---:|---:|---:|---:|
| 集保 | 7,855,256 | 2,043,014 | 1,230,807 | 15.67%／60.24% | 245.10 MiB |
| 行情 | 1,924,021 | 441,507 | 438,118 | 22.77%／99.23% | 123.36 MiB |

- 代號／日期排序、月分片與 64 Ki 列下，Zstd 1／3／6 的集保大小為 1,206,473／1,230,807／1,185,323 B，寫入為 177／167／184 ms。行情大小為 448,264／438,118／428,686 B，寫入為 52／49／62 ms。實際月分片為集保 2 片／6 個 Row Group、行情 6 片／6 個 Row Group；兩組索引各 16 KiB。
- 窄窗口行情以 SQLite 篩片可減少 6→1 片，暖查詢 P50／P95 從 3.13／3.52 ms 降至 2.37／2.90 ms。同日雙市場 6→2 片，P50 3.33→2.65 ms。跨月全掃描 6 片，P50 5.04→5.14 ms。集保窄窗口 2→1 片，暖 P50 2.98→2.56 ms。候選設定新連線 P50 約 12.39–16.81 ms。每 10 ms 取樣的暫存使用峰值為 0 B。
- 真實增量及合併的集保測 70,329 列，寫入 20.85 ms、合併 64.69 ms。TWSE 11-26 測 1,339 列，寫入 3.47 ms、合併 10.50 ms。兩組合併列與基準一致。

- 首選候選為 `dataset/market/year/month`、Zstd 3、64 Ki 列 Row Group、依代號／日期排序。Zstd 6 再省約 2–4%，但樣本寫入較慢。日行情單片小於 64 Ki 列，128／256 Ki 列設定產生相同實際群組，需更大的合法樣本再評估。集保可續測較長期間及 128 Ki 列；本次月與季對集保剛好分組相同。較少的大分片可降低建檔成本與總大小，仍須衡量跨月選片失去的裁剪能力。16／64／128 MiB 的實際分片門檻等待較大樣本，避免用複製列填滿。
- SQLite 只依市場與日期選片。窄窗口受益，全選片時收益有限。DB 與查詢使用 DuckDB 和標準函式庫即可，不增加 Polars 或 PyArrow。RSS 是整個沙盒的峰值，包含 CSV 對帳、寫入與查詢，應以後續 Windows 工作負載另定上限。
- 真實樣本的 Parquet 往返以雙向 `EXCEPT ALL` 驗欄位，查詢與 Python CSV 獨立聚合逐一比對。另量測單日新增與同分區合併。崩潰情境採合成資料。驗了分片寫完／manifest 切換後兩個程序退出點、重送無變更、同鍵不同值拒絕、舊重複合併、缺日、模擬 ENOSPC、索引遺失／損壞重建、分片 SHA 不符拒讀、舊快照分片仍可讀。實機硬中斷、實際磁碟耗盡、並行程序壓力、完整市場的連續 6／12 個月、嚴格歷史時點及正式策略回歸仍待驗。

### 05 Nanachi 重用評估

上游固定提交 `894ad90dc142bc102f6b8e3a8b08052331b27cd5`，MIT 同時列 nanachi1212 與 tickflow-stock-panel contributors。參考 `backend/app/parquet.py` 的顯式 schema／相容讀取、`services/kline_sync.py` 的來源能力檢查、`taiwan/data_health_center.py` 的缺值與過期檢核，以及 `taiwan/backfill_worker.py` 的分批續跑、鎖與狀態原子更新。`taiwan/daily_store.py` 驗證每日分區、去重、暫存後以原子替換發布的做法。試點依本專案不可變分片契約，改用 manifest 切換和索引重建。這些模組耦合 Polars、應用服務與資料目錄，既有型別還包含 Float64 成交量，因此沿用設計思路並以 DuckDB／SQLite 實作沙盒。上游程式唯讀檢視，無程式碼或金融資料匯入。[固定原始碼](https://github.com/nanachi1212/TWstockfor_tick-stock-panel/tree/894ad90dc142bc102f6b8e3a8b08052331b27cd5/backend/app) [MIT 授權](https://github.com/nanachi1212/TWstockfor_tick-stock-panel/blob/894ad90dc142bc102f6b8e3a8b08052331b27cd5/LICENSE)

### 最小重現

在候選 checkout 根目錄以 Linux 及 Python 3.12 執行。所有金融樣本存於操作者指定的暫存路徑，PR 僅含來源清單、程式與統計證據。

```sh
pilot_tmp=$(mktemp -d)
pilot_qa=desktop/qa/storage_pilot
python3 -m venv "$pilot_tmp/venv"
pilot_py="$pilot_tmp/venv/bin/python"
"$pilot_py" -m pip install duckdb==1.4.4
"$pilot_py" "$pilot_qa/sources.py" tdcc "$pilot_tmp/source"
"$pilot_py" "$pilot_qa/sources.py" daily "$pilot_tmp/source"
"$pilot_py" "$pilot_qa/benchmark.py" tdcc --input "$pilot_tmp/source/tdcc.csv"
"$pilot_py" "$pilot_qa/benchmark.py" daily --input "$pilot_tmp/source/daily.csv"
"$pilot_py" "$pilot_qa/benchmark.py" recovery
```

已有固定快取時可在 `sources.py` 加 `--offline`。重現同日 OpenAPI 對帳可執行 `sources.py reconcile <樣本暫存目錄>`。輪替後需提供 `sources.json` 指定且 SHA 一致的 11-27 官源原件，程式會拒絕日期已輪替或內容不同的即時回應。遠端及 Windows 套件量測見 [共享資料倉指引](GITHUB_DATA_REPOSITORY.md#5-b030-公開端點與封裝量測review)。

試點可透過關閉未合併 PR 或在 develop 單獨反轉本批提交回退。沙盒未接入主程式、更新器、個人資料根或正式封裝。
