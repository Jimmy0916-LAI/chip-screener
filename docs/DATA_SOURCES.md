# 資料來源

| 來源 | 實際用途、涵蓋及品質 |
| --- | --- |
| TDCC 官方 1–5 | 集保週資料，核對 1–17 級、股數、戶數及分母。官方資料授權參照 [政府資料開放平台](https://data.gov.tw/dataset/11452)。歷史備份公布時點須另證。 |
| TWSE／TPEx OpenAPI | 上市櫃名單、單日行情及交易日曆。RC4 CI 名單為 1,092／899，單日行情 1,091／862，來源交易日可能不同。再散布依各來源條款核對。 |
| FinMind | 個股日 K 與股本，採逐股快取。日 K 覆蓋與股本可用時點待驗。快取與共享授權須按服務條款確認。 |
| 手動 CSV | 保留來源，時點待證，不能進嚴格歷史判定。歷史格式及解析缺陷見架構。 |
| 第三方歷史與券商分點 | 研究候選。逐項驗授權、缺期、修訂、單位及涵蓋；未上榜保留缺值，分點為券商通路。 |

[外部來源與樣本原始調查](research/EXTERNAL_DATA_SOURCES_20261127.md) · [RC4 資料盤點](https://github.com/Jimmy0916-LAI/chip-screener/blob/2c4a29dcd1a075890313fd47602f63d887cc2b41/docs/archive/main-20261128/PROJECT_STATE.md) · [資料契約](DATA_SCHEMA.md)

個人保存、使用者匯入、匯出與再散布為不同權限；禁止共享不代表自動允許保存或分析。分點來源須按具體條款與資格分別確認；未確認前不抓取、不分發、不宣稱全市場覆蓋。允許私人歷史時只寫 personal_data，預設不傳 GitHub。

## 優先外部資源（01、04、05；2026-11-29 核對）

使用者核定集保歷史回補起點為 2026-04-30（含），無須搜尋更早週次。以下為優先候選來源，不代表資料或模組已獨立驗收。官方資料及現行契約仍為對帳權威。

| ID | 資源與已查證資訊 | 使用批次及限制 |
|---|---|---|
| 01 | [wirelessr/tdcc-opendata-archive](https://github.com/wirelessr/tdcc-opendata-archive)：README 聲明腳本 MIT、資料政府資料開放授權第 1 版，須保留來源；2026 目錄實查有 31 個 CSV，2026-04-30 至 2026-11-27。 | B03.0／B04.1 優先回補；核對授權原文、交易週、原始檔 SHA、17 級、分母、單位、母體、官方固定案例及可證公布時點，不能用快照日或下載日代替公布日。檔名存在不等於有效覆蓋。 |
| 04 | [yukishirotsubasa/tw-stock-data-release](https://github.com/yukishirotsubasa/tw-stock-data-release)；[daily-close-csv](https://github.com/yukishirotsubasa/tw-stock-data-release/releases/tag/daily-close-csv)：實查 69 項附件，包含 2004–2025 各年度 ZIP 與 2026 週包。README 記載 OHLCV、TWSE/TPEx 及代號名稱篩選；根目錄未見 LICENSE，資料與程式重用權限未確認。 | B03.0／B04.3／v0.8.0 優先評估；先核實授權及實際樣本，分市場核對最早日、停牌、休市、歷史母體、ETF、缺日、重複、交易單位及復權口徑。不可把 2004 年年度包當作上市櫃均自 2004 完整覆蓋，不可把來源自訂股票池直接當全市場。起始行情日期由實際需求與覆蓋決定，未授權不得鏡像或重用程式。 |
| 05 | [nanachi1212/TWstockfor_tick-stock-panel](https://github.com/nanachi1212/TWstockfor_tick-stock-panel)；[Releases](https://github.com/nanachi1212/TWstockfor_tick-stock-panel/releases)：實查 LICENSE 為 MIT（需保留著作權及授權通知）；backend/pyproject.toml 列 DuckDB、Polars、PyArrow 等依賴，README 記載官方資料、seed、增量更新、資料健康及 Windows 封裝。 | B03.0／B03.2／B04／B06.3 按需選擇性重用或參考；逐模組釘定外部 commit、檔案、授權、依賴、契約與測試，先評估重用收益及封裝成本。其 LOCALAPPDATA、安裝器、常駐／排程、資料來源與既有產品架構不可直接移植；沿用本專案 personal_data、ZIP、關窗釋放、資料服務及驗收。不得因此預設新增 Polars/PyArrow 或其他依賴；由 B03.0 實測決定。MIT 程式授權不代表金融資料授權。 |

按需外部資源操作指引：[chip-screener-external-data Skill](../skills/chip-screener-external-data/SKILL.md)。完整研究歷史：[PR #9](https://github.com/Jimmy0916-LAI/chip-screener/pull/9)（尚開放、固定研究提交 c58f544ed608d2cfd7fc179d70c44de4c54c2d5a）；僅查相關章節，不直接合併舊企劃。外部專案唯讀，禁止修改。實際 CSV/ZIP 內容、完整率、金融資料再散布與採用模組均尚未驗收。
