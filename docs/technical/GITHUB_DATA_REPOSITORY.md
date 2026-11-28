# GitHub 共享資料倉技術指引

狀態：2026-11-29 核定 GitHub 為主要分發來源；建庫 403、資料授權及遠端讀取模式仍待驗。此檔只管理共享資料，不是程式發布通道。

## 1. Repo 與 catalog

- 程式 repo 與資料 repo 分離。全域 catalog 指向年度資料 repo（例如 data2026、data2027，視規模再分月），每一資料版本 manifest 按 dataset/market/year/month/part 索引；不硬編碼數十個 URL，不以使用者電腦時間猜資料已發布。資料 API／adapter 隔離實體位置，未來可在不改 UI／策略的情況遷移分發服務。
- Git 普通版本庫優先存小型文字 catalog、schema、工具及授權說明。大型不可變 Parquet 分片優先評估年度 repo 的 Release assets（必要時小分片 Git blob；不預設採 LFS），避免反覆提交二進位資料造成 Git 歷史膨脹。GitHub 一般 Git 檔案硬限制 100 MiB，單一 Release asset 須低於 2 GiB；分片實際目標由 B03.0 決定，遠低於上限，遵守 GitHub 服務條款與實際限流。不可假定無限免費資料倉。
- catalog/manifest 保存 DATA_SCHEMA 要求的 dataset、market、instrument_id、日期區間、可用時點、來源、授權、schema/data_version/revision、列數、大小、SHA-256、不可變資產 ID／URL、覆蓋與驗證狀態。小型 JSON catalog 可在工作階段建立 SQLite 索引；私人歷史索引留 personal_data，普通共享市場資料不永久落地。空 catalog 清楚標明無資料，絕不造假資料。版本指標與 manifest 固定 hash、可信來源及授權，禁止 URL 或版本任意替換。

## 2. 寫入、修訂與發布

僅授權管理者／CI 有寫入權限；一般程式預設唯讀，不內嵌 repo write token。驗來源合法性（個人保存、匯出、轉發分別確認）、解析、對帳、去重、來源日期、版本、SHA-256、欄位及數值，暫存新分片；上傳不可變資產，再遠端驗證可下載與雜湊／大小，建立完整新 manifest 後才原子切換 catalog 指標（Git 提交或受控 CI 串行，拒絕競態）。舊 manifest 與資產保留供研究重現與回退；不覆寫同名內容或把舊 URL 指到新版，合併只影響相關分區。刪除舊資料須先查版本引用、授權及批准。私人分點、個人設定、API 金鑰、未確認授權內容一律不傳。

## 3. 讀取模式及完整性

- DuckDB httpfs 可利用 HTTPS Range 讀遠端 Parquet 的部分欄位／row group，但 GitHub Raw／Release／私庫 API 的 redirect、Range 206、Content-Range、認證、限流、TLS 與 token 跨主機處理必須在真實目標端點驗證；不得假設都支援。不得把個資／token 放 URL 或日誌，不關閉 TLS，避免任意 URL／SQL、路徑遍歷及不可信擴充。
- 完整 SHA-256 需要讀完整資產；部分 Range 讀取不能聲稱已驗完整檔 hash。初始可靠模式為依 catalog 選最小分片，在安裝目錄有界工作暫存（小片可 RAM），驗完整 SHA-256、schema 後交 DuckDB 查詢並清除；可另驗可信不可變端點與可獨立驗證分段的直接 Range 模式，證據等級明示，需嚴格完整性的研究不得把部分驗證當完整。下載失敗保留使用者私人資料與已驗工作階段結果，離線不宣稱新資料已更新。
- B03.0 實測直接 Range 與下載驗證兩模式：不同 Raw／Release、公開／授權私有端點、轉址、Range 200/206、限流、TLS、完整性、資料量、延遲、RSS、暫存及關閉清理，優先採可驗、穩定且符合容量限制的模式。403 無法取得權限則標 BLOCKED；不得用未授權私庫連線或改成不安全的匿名公開。公開分發仍受資料來源及產品批准限制。

## 4. 覆蓋、補缺與擴容

以交易日曆、歷史股票母體及資料種類計應有／已驗覆蓋，缺週、缺日、停牌、零成交、未發布與來源不供應分開；按缺漏分片增量抓取、限流退避、冪等、續跑；查詢 UI 明示資料版本與來源。先 B03.0 實測；B03.1 建真實 catalog／授權分片，B03.2 接共用 adapter，B04 對帳恢復市場主流程。以容量、Git/Release 限額、延遲和營運成本為指標，達限制先評估更合適的物件儲存而非任意創建 repo 或規避限制。新分發服務須另經決策，不改變個人資料位置。

參考：[DuckDB HTTPS](https://duckdb.org/docs/current/core_extensions/httpfs/https)、[GitHub repository limits](https://docs.github.com/en/repositories/creating-and-managing-repositories/repository-limits)、[large files](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)、[releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)。
