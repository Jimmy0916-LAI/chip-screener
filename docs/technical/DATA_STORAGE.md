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
