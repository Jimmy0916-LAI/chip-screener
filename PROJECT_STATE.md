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
| B01 | 文件統一 | 單一狀態、權威文件精簡、無衝突 | PASS |
| B06.0 | 獨立模組試點 | 不啟動主程式即可測試、接入後無回歸 | PASS |
| B02.1 | TLS／啟動 | 原 Windows 11 網路 RC7 正常 | REVIEW |
| B02.2 | 更新 | RC7→RC8、固定入口、失敗回退 | TODO |
| B02.3 | 三項交付與指引 | 完整 ZIP 根目錄僅 EXE、使用指引.html、resources；B02.4 後驗舊版遷移及更新回退 | TODO |
| B02.4 | 可攜式個人資料 | resources/personal_data 單一權威位置、設定遷移、手動搬移與更新失敗零資料損失 | FAIL（F04–F05 候選複驗）；整合 BLOCKED |
| B03.0 | 資料技術試點 | 真實合法代表樣本、壓縮／分片／查詢／RAM／封裝量測、遠端讀取模式與可恢復性 | BLOCKED |
| B03.1 | 資料倉 | 真實索引及授權分片可讀 | BLOCKED |
| B03.2 | 資料服務 | 按需讀取、RAM、錯誤與缺失處理 | TODO |
| B04.1 | 集保 | 自 2026-04-30 歷史回補與固定案例對帳 | TODO |
| B04.2 | 名單 | 股票池及歷史涵蓋 | TODO |
| B04.3 | 行情 | 日 K 覆蓋及可用時點 | TODO |
| B04.4 | 全市場篩選 | 同窗計算與 CSV 一致 | TODO |
| B05.1 | SAVE | 拒寫、部分寫入、重開設定一致 | REVIEW |
| B05.2 | CSV | 日期、必填值、預覽及失敗保留原資料 | REVIEW |
| B05.3 | PEAK | 加入未來行情／股本不改歷史結果 | REVIEW |
| B05.4 | 券商分點（移至 v0.6.6） | 合法來源、當日／60 交易日覆蓋、全市場目標、對帳、續跑與容量 | BLOCKED（v0.6.6） |
| B05.5 | AI | 四家供應商、金鑰隔離、停用零外送、降級及純模擬 | REVIEW |
| B06.1 | 後端 | 路由與服務分離 | TODO |
| B06.2 | 前端 | 功能狀態、事件、UI、資料存取分離 | TODO |
| B06.3 | 資源 | 關窗後釋放程序及暫存 | TODO |
| B07 | 發布驗收 | 完整回歸、實機、批准 | TODO |

B01、B06.0 已通過。接續 B02.1 原 Windows 11 TLS 實機確認，再 B02.2；B02.4 可獨立規格化與沙盒開發，最終 B02.3 交付須整合並驗收 B02.2、B02.4。資料倉受阻不阻止無依賴的沙盒開發。依賴未驗收不得接入或發布。B05.4 進階分點經產品決策移至 v0.6.6；既有分點入口不得冒充完整可用功能。

## B01 獨立驗收｜PASS

- 2026-11-29（台北時間），靜態文件驗收，候選 `0c49a857390da792160a29fdbe1c20bdd1f20e63`。六份核心文件、權威來源一致性、develop 唯一即時狀態、歷史固定引用、README 更新契約、main/develop 下載指標及清理範圍均通過。
- [清理前至候選 Git 差異](https://github.com/Jimmy0916-LAI/chip-screener/compare/2c4a29dcd1a075890313fd47602f63d887cc2b41...0c49a857390da792160a29fdbe1c20bdd1f20e63)：僅 Markdown 變更，該固定比較範圍移除 17 份文件（原施工紀錄為 18）；歷史保留於 Git。main README 與 develop 一致，Stable 空、Beta RC4，未切換公開通道。
- 原清理交接記錄：#1–7、#14–15（提交已納入 develop）、#18、#21 已關閉；#9–13 暫留，#19 更新修復待驗。此為既有紀錄，非本批重新審查 PR。
- 僅 B01 結案；產品功能、成品 ZIP、Windows 11、TLS、資料中心及正式發布不在本次驗收範圍，既有阻塞及待驗狀態不變。

## B06.0 獨立驗收｜PASS

- develop 基準 `af9f80bba8fc1cb5b1ff86c1ee3a2aaa6789e3ec`。Node 24.22.3 執行 `node --test desktop/qa/signal-engine.test.cjs`，基準 8/8，候選 11/11（10 項核心測試、1 項正式呼叫端相容性測試）。
- 正式 `signal-engine.js` 只依賴 JavaScript 內建功能。由 `build_dashboard.py` 載入同一份腳本，`core/settings.js` 與策略設定頁驗證參數，篩選頁將週引擎結果及日 K 快取傳入。既有計算保留，契約與回退步驟見 [技術架構](ARCHITECTURE.md#b060-策略引擎契約)。
- Linux Chromium 156／Playwright 1.62 執行正式建置的 renderer，透過迴路本機服務及合成日 K 完成 065-S01–04。涵蓋 MACD、突破前高、集保列狀態、任一／全部、缺行情、具名策略重載及 CSV 一致性，無瀏覽器頁面錯誤。開發端結果已由獨立驗收複驗。
- 候選 `f0df9e69dbf1de827acbe23641c245b66bcfc79b`，[PR #22](https://github.com/Jimmy0916-LAI/chip-screener/pull/22)，已合併至 develop，落點 `e933f8029f4d6d82caa351d7e0f0d68f628095b0`。獨立驗收回報：Node 8/8→11/11、Chromium 143／Playwright 1.62 正式 renderer 065-S01–04、引擎逐字一致、頁面錯誤 0、反向差異還原基準；Windows Server 2022 build/windows 通過，證據 ZIP 雜湊及完整性通過。執行長另核對候選與 [CI run 46167454603](https://github.com/Jimmy0916-LAI/chip-screener/actions/runs/46167454603) 成功狀態及合併結果。Windows 11 實機、實際 Release ZIP、真實網路日 K 未驗，本次僅模組試點結案。回退使用針對合併落點的 PR 並重跑回歸。

## 當前任務｜B02.1（TLS 實機，REVIEW）

- 先使用 PR #19 固定 RC7 候選，在原曾失敗的 Windows 11 網路執行 T01；成功後再執行 T02 RC7→RC8。不可把 Windows Server 證據當作實機結果。若失敗僅定位並修復該問題；不改公開通道。

## B03.0 獨立驗收｜BLOCKED（保留子項成果）

- 固定基準 `b0a0b154f48136c5dd9f3dfbfecc67e40531a13f`、候選 `5c6fbec690dc4a31a3e9de242d95382ba024ad69`、[PR #23](https://github.com/Jimmy0916-LAI/chip-screener/pull/23)。2026-11-29 獨立驗收回報整批 BLOCKED；執行長核對遠端候選後記錄。PR 保持開放、未合併，候選內 REVIEW 為歷史施工狀態，本 develop 紀錄為現行結論。保留所有已通過的子項及 [固定量測證據](https://github.com/Jimmy0916-LAI/chip-screener/blob/5c6fbec690dc4a31a3e9de242d95382ba024ad69/desktop/qa/storage_pilot/evidence.json)，補驗不得無故重做。
- 限定 PASS：8 檔僅文件與 QA；19 個來源檔 SHA 一致；集保 278,103 列、16,359 代號／週組合、11/20 2330 固定對帳；行情 30,395 列限代表樣本（TWSE 17,270、TPEx 13,125）。Parquet 往返、DuckDB／SQLite／Python 聚合一致；原 CSV 比率 15.67%／22.77%，獨立量測 RSS 261.62／133.61 MiB；增量合併、兩處程序退出、模擬磁碟不足、重送衝突、索引重建及分片損壞拒讀通過。公開 Raw／Release Range 206 與完整下載 SHA 通過所測資產，直接 Raw 查詢與驗全檔後查詢 7,470 列一致。Windows Server CI 及封裝估算通過（DuckDB +11.66 MiB，含 httpfs +27.36 MiB），不代表依賴已封裝或 Win11 通過。
- FAIL：TPEx 歸檔 11/27 OHLC 1,014/1,014 相符，成交股數僅 74/1,014 相符；13,125 列 tpex_archive_unverified 限隔離效能測試，正式資料入口必須拒收未驗口徑。不得臆測差異原因、任意倍率校正或用於正式回測；查明交易範圍與單位，對照官方來源，另行核准後才接入。
- 暫定值：市場／年月、Zstd 3、64 Ki 列 Row Group、代號／日期排序。集保 Zstd 1 樣本反而較小；行情 Row Group 未達規模差異；OS 快取未清。正式採用參數需大樣本實測，不降原門檻。遠端優先有界暫存全檔 SHA 後查詢；直接 Range 不能替代全檔 SHA。
- 待補：實際授權共享庫及私庫端點、實際 Release Parquet、限流與降級、連續 6／12 月、16／64／128 MiB 分片、歷史可用時點、並行復原、實際磁碟耗盡、Windows 內嵌 Python 相容及 Win11。04 無明確授權，不取用附件、不鏡像；分點合法樣本留 v0.6.6。B03.1 仍 BLOCKED。補驗先取得合法資料及真實授權測試端點；同一固定候選保留既有 PASS，新增證據後獨立複驗受影響項目。不得接入 B03.2 或發布未驗資料。
- 執行安排：B02.1／B02.2 實機路線不變；可先推進無依賴的 B02.4 個人資料沙盒（不接正式更新器、不引入 DuckDB、不修改既有候選），不因 B03.0 阻塞停工。

## B02.4 修復候選施工交接｜REVIEW（歷史紀錄）

- 2026-11-29（台北時間），[PR #24](https://github.com/Jimmy0916-LAI/chip-screener/pull/24) 新固定候選 `5efa6378c341f7371f1105e4ea85726d49a4a3ac`，開發基準 `e79661f7b2c5b5b1e99737466816b2706a820ae6`；執行長核對遠端 head、基準、9 檔差異及兩組 CI 成功。PR 開放、未合併；變更限沙盒、QA、CI、文件與排除規則。
- 開發回報：F01 不相容／未知資料庫拒絕覆寫；確認相容且損壞時先封存原檔及可判定非作用中日誌並驗 SHA。F02 驗核准來源與唯一相符暫存後續跑，未知暫存／來源變更／越界拒絕。F03 SQLite 開檔前唯讀檔頭拒絕 WAL（包括 checkpoint 後無附屬檔）。原 16 項加 7 項回歸，Linux 23/23、Windows D: 22 PASS/1 POSIX SKIP、既有設定及手動匯入 3/3 為開發回報；[沙盒 CI](https://github.com/Jimmy0916-LAI/chip-screener/actions/runs/46254050200) 及 [Windows 建置 CI](https://github.com/Jimmy0916-LAI/chip-screener/actions/runs/46254050185) 兩組工作成功已核對，未獨立執行測試。
- 下一步：Work 獨立複驗固定候選，重現原三缺陷、核對修復及受影響回歸、資料 SHA 與失敗封存；不接正式 renderer／更新器，不合併、不發布。原獨立 FAIL 不撤銷；新候選 REVIEW 不等於 PASS。B02.1／B02.2 實機及 B02.4 正式整合前置不變。
- 合夥人交接：可交付固定原始碼與隔離測試證據，禁止將沙盒候選宣稱已修復正式成品。新 Release、Stable 與 Beta 指標暫不切換；待實際成品及必要實機／回歸驗收通過後依 ACCEPTANCE 與創辦人批准發布。

## B02.4 修復候選獨立複驗｜FAIL（沙盒）；正式整合 BLOCKED
- 2026-11-29（台北時間），[PR #24](https://github.com/Jimmy0916-LAI/chip-screener/pull/24)。固定開發基準 `e79661f7b2c5b5b1e99737466816b2706a820ae6`，複驗候選 `5efa6378c341f7371f1105e4ea85726d49a4a3ac`，原失敗候選 `d1d7b1de09b9d3bf70002b83ac4733fa2262a574`。本節為獨立複驗結論，保留原施工與失敗紀錄。
- 原 F01–F03 案例均修復：外來有效 schema 42 的現行資料庫及紀錄、SHA 保留。manifest 暫存寫完後中斷，可用同一已核准 SHA 重試並重入。WAL 無附屬檔時，檢查、重開、備份及還原均拒絕，現行與備份 SHA 不變。封存 manifest 拒寫時，現行檔、備份及日誌 SHA 不變，允許寫入後可安全還原。
- 仍不結案。備份目的地若已有完整的外來或同應用程式較新 SQLite，`backup_database()` 仍以 schema 1 覆寫，原備份表及一筆測試紀錄消失。此風險原候選已存在。新增回歸：在 `.pending` 剛由本次遷移建立並仍為空時退出，原候選可用原 SHA 續跑，新候選拒絕。兩版均保留舊來源，新候選未發布半成品。
- Linux 獨立重跑 23/23，既有設定與手動匯入 3/3。[沙盒 CI](https://github.com/Jimmy0916-LAI/chip-screener/actions/runs/46254050200) Linux 23/23、Windows Server 2025 原生 D: 22 PASS/1 POSIX SKIP。[Windows 舊成品 CI](https://github.com/Jimmy0916-LAI/chip-screener/actions/runs/46254050185) 為 RC5 既有產品回歸，ZIP、SHA 與 CI manifest 對應 `4f19982ab65ab6e6d906c4a0a1a7a737f3390fc8`，Git tree 與候選相同，未封裝 PersonalStore。驗收候選未接入產品。
- 補驗備份目的地不相容／不明資料拒絕且 SHA 不變，以及剛建立暫存目錄中斷後安全重試。整合、正式更新回退、Win11 實機與發布驗收仍待驗，公開通道暫不切換。

### 執行長決議｜F04–F05 最小修復

- 2026-11-29：維持本候選 FAIL，正式整合 BLOCKED；原 PR #24 原分支接續。F01–F03 原案例及已通過的獨立證據保留。新缺陷編號與優先級由執行長指定。
- P0 B02.4-F04：備份目的地保護。對外來 ID、同 ID 較新 schema、未知／拒讀／損壞／作用中日誌及無法確認所有權的既有目的地 fail closed；不得覆寫或刪除原檔、附屬檔及紀錄。合法既有備份更新須符合契約，並驗中斷、拒寫、原子提交及原備份保留。檢查備份與還原相同的安全邊界，不降低現行保護。
- P1 B02.4-F05：空 .pending 建立後、manifest 暫存寫入前中斷的續跑回歸。以可驗所有權、核准來源指紋及狀態的 staging 協議解決，不把任意空目錄視為己有，不清除未知內容。覆蓋建立 staging／寫入 manifest／原子替換／後續發布各持久化中斷邊界、重複重試、來源變更、未知檔、越界及併發衝突；未知狀態安全拒絕並保留資料。
- Codex Sol 高施工；先重現兩項，新增永久回歸，保留原 23 項及既有設定／匯入 3 項，Linux／Windows 沙盒 CI，提交固定 SHA、差異、證據與限制。Work Sol 高獨立複驗後另決議。只改 PersonalStore 沙盒、必要 QA／CI 及契約文件，禁止接正式主程式、更新器、改 RC7/8、B03 或發布通道。B02.1／B02.2 實機主線照舊。

## B02.4 F04–F05 修復候選｜REVIEW（歷史施工紀錄）

- 2026-11-29（台北時間）：[PR #24](https://github.com/Jimmy0916-LAI/chip-screener/pull/24)，開發基準 `9006544034c0626d4982545eaed925a18fce63df`、前次失敗候選 `5efa6378c341f7371f1105e4ea85726d49a4a3ac`、新候選 `9289dca54d79944edb29ad97b5b1a9d427c9e576`。執行長核對 head、基準、前候選至新候選四檔差異（store、QA、資料契約、狀態）及兩組 CI 成功；未獨立執行測試，PR 未合併。
- 開發回報 F04：備份替換前唯讀驗格式、schema、日誌、完整性與資料根所有權；外來及較新 schema、拒寫及提交前中斷保留原 SHA，合法更新可原子提交及還原。F05：先持久化含交易 ID 及核准來源 SHA 的意圖，再建專屬 staging；13 個中斷點、重複中斷、來源變更、未知暫存等開發測試通過，舊來源 SHA 不變。原 23 項加 5 項，Linux 28/28、Windows D: 27 PASS/1 POSIX SKIP、既有設定及匯入 3/3 為開發回報。[沙盒 CI](https://github.com/Jimmy0916-LAI/chip-screener/actions/runs/46262241079) 及 [Windows 建置 CI](https://github.com/Jimmy0916-LAI/chip-screener/actions/runs/46262241043) 成功。
- Work Sol 高獨立複驗 F04–F05，重跑 28 項與受影響回歸；驗備份所有權、拒寫、中斷、合法更新與還原，交易意圖/staging 所有權、各持久化邊界及重入、陌生暫存/來源變更/競爭拒絕；保留 F01–F03 已驗證據並確認受影響案例無回歸。舊無所有權標識備份不得擅自覆寫；跨 SQLite runtime 暫存續跑、實機斷電、不遵循操作鎖的外部寫入尚待驗，按契約區分阻擋與未測限制，不將程序退出等同斷電。
- 原兩次獨立 FAIL 為固定歷史候選結論，不撤銷。新候選僅 REVIEW；正式 renderer／更新器接入、Win11 實機、B02.1／B02.2 及正式發布閘門不變。不得合併或發布，公開 Beta RC4 維持不變。

## B02.4 F04–F05 獨立複驗｜FAIL（沙盒）；正式整合 BLOCKED
- 2026-11-29（台北時間），[PR #24](https://github.com/Jimmy0916-LAI/chip-screener/pull/24)。開發基準 `9006544034c0626d4982545eaed925a18fce63df`，前次失敗候選 `5efa6378c341f7371f1105e4ea85726d49a4a3ac`，本次固定候選 `9289dca54d79944edb29ad97b5b1a9d427c9e576`。本輪差異 4 檔，限沙盒、測試與文件，歷史驗收紀錄保留。
- F04 原案例 PASS。舊候選覆寫不同及相同 application ID 的 schema 42 備份，新候選拒絕且保留 SHA、表與一筆紀錄。備份所有權、拒寫、提交前程序退出、合法替換與還原通過。另在最後核對前換入另一資料根的備份，候選拒絕且保留它。
- F05 原案例 PASS。舊候選在建立空 .pending 後退出無法續跑；新候選在自己的空 staging 以原核准 SHA 正常續跑，舊來源 SHA 不變。13 個中斷點、重複中斷、來源變更、未知／越界暫存與操作鎖競爭皆通過。
- **P0 資料覆寫阻擋。** [共用 schema 檢查](https://github.com/Jimmy0916-LAI/chip-screener/blob/9289dca54d79944edb29ad97b5b1a9d427c9e576/desktop/sandbox/personal_data/store.py#L158) 的 `LIKE 'sqlite_%'` 將底線當單字元萬用字元，漏掉合法的 `sqliteX_personal`。在所有權及 SQLite integrity_check 均通過的資料庫中新增此表與一筆紀錄，分別執行 backup_database()／restore_database()，兩者均成功返回但覆寫目的地，SHA 改變且該表和紀錄消失。須精確區分 SQLite 內部名稱與一般名稱，補備份及還原拒絕覆寫的獨立回歸；未修正前不結案。此案例於操作前放入資料，無外部競爭。
- Linux 獨立重跑 Python 3.12.14／SQLite 3.53.1 及 Python 3.13.5／SQLite 3.46.1，各 28/28，受影響 renderer 3/3，原 F01–F03 有效證據保留。[沙盒 CI](https://github.com/Jimmy0916-LAI/chip-screener/actions/runs/46262241079) Windows Server 2025 原生 D: 27 PASS／1 POSIX SKIP；[Windows 舊成品 CI](https://github.com/Jimmy0916-LAI/chip-screener/actions/runs/46262241043) 成功，CI Git tree 與候選相同，正式接入與 Win11 實機未驗。
- 兩種 Linux SQLite runtime 各自留下半寫映像，換另一種後均續跑成功，僅支持該測試組合。其他 runtime 若映像不同，契約要求停止並保留暫存；正式整合須交代 runtime 相容與復原入口，實機斷電及不遵循鎖的外部寫入依正式整合範圍處理。程序退出與合作鎖測試的通過不擴大為這些情境的保證。

### 執行長決議｜P0 B02.4-F06 最小修復

- 固定失敗候選 `9289dca54d79944edb29ad97b5b1a9d427c9e576`，原 PR #24 接續；本候選 FAIL、正式整合 BLOCKED。F01–F05 原案例及兩種 Linux runtime、28 項模組與 3 項回歸有效獨立證據保留。
- F06：共用 verify_db() 的 SQL LIKE 'sqlite_%' 將底線視為萬用字元，漏驗 sqliteX_personal；執行長已核對固定候選原始碼。精確辨識必要 SQLite 內部物件，優先完整列舉 catalog 並以明確允許契約驗證，不以廣泛名稱模式忽略未知物件；檢查所有呼叫端及同類篩選。未知表、索引、view、trigger 等一律 fail closed；兼容合法內部索引及已核定 schema，不放寬 ID、所有權、日誌、完整性或備份還原保護。
- Codex Sol 中：先重現兩入口資料遺失，再做最小修復與永久參數化回歸，包含 sqliteX_personal、大小寫與相似前綴、一般額外 schema 物件、合法內部物件；兩入口拒絕後原檔、附屬檔 SHA、表及紀錄不變，正常備份/還原仍通過。保留原 28 項及既有 3 項回歸，Linux/Windows 沙盒 CI。只改相關 schema 驗證、QA 與必要契約/狀態文件，不重構遷移。交固定候選 Work Sol 高獨立複驗；不合併、不接正式產品、不發布。
- Win11 內嵌 runtime、實機斷電、停止所有寫入端、正式更新回退等仍屬後續整合驗收，不降低既有門檻。B02.1/B02.2 實機主線及 RC4 下載指標不變。

## B02.4 原獨立驗收｜FAIL（歷史固定候選）；正式整合 BLOCKED

- 基準 `73688351b1b3e11c6d5a07ef3a8844b3e1e57a33`、固定失敗候選 `d1d7b1de09b9d3bf70002b83ac4733fa2262a574`、[PR #24](https://github.com/Jimmy0916-LAI/chip-screener/pull/24)。2026-11-29 獨立驗收回報，執行長核對遠端候選一致；PR 未合併，禁止合併失敗候選。保留已驗子項及原始候選，原 PR 繼續最小修復。
- P0（B02.4-F01）：restore_database() 將不同 application_id、schema 42 且 integrity_check 通過的現行 SQLite 判為損壞，以 schema 1 備份覆寫，測試資料表及紀錄消失。修復前重現；區分損壞、不相容、無法判定及缺檔，對不相容／未知／拒讀一律 fail closed；現行資料及附屬檔不得變更。驗不同 application_id、同 ID 較新 schema、未知 ID、讀取錯誤及正常受控還原。真正損壞時的合法恢復仍須保留原始故障資料及一致性證據，禁止靜默丟失。
- P1（B02.4-F02）：遷移在 .pending 暫存檔已寫、manifest 尚未原子替換的中斷點，原始資料 SHA 不變但同來源與核准 SHA 重試發生 ConflictError。修復須可辨識本次未提交工作、驗指紋、只清理或續跑自身已驗 staging；來源變更、不明 pending、真衝突及路徑越界仍拒絕，保留來源與使用者資料。新增該中斷點及重複重試測試，保留原較晚中斷點測試。
- P1（B02.4-F03）：活躍 WAL/SHM 已拒絕，但 checkpoint 後無附屬檔的 WAL 資料庫仍被接受，違反 rollback journal 契約。以不改變來源的方式檢查實際 journal_mode 或等效檔案狀態；檢查、備份、還原、重開均拒絕不支援的模式，不得為了驗證偷偷改寫來源或強制 checkpoint；若未來支援 WAL 需另訂遷移契約。本案例未觀察到資料遺失。
- 已通過：9 檔差異限沙盒、QA、獨立 CI、文件與排除規則；Linux 原 16/16、既有 renderer 3/3；Windows Server 2025 D: 15 PASS/1 POSIX SKIP（[模組 CI](https://github.com/Jimmy0916-LAI/chip-screener/actions/runs/46249413662)），原成品 [CI](https://github.com/Jimmy0916-LAI/chip-screener/actions/runs/46249413619) 通過。固定安裝根、拒寫不外存、symlink/junction/硬連結及名稱拒絕、已知憑證欄位隔離、64 MiB 實寫替身 SHA/身分/mtime 保留與同磁碟搬移均有獨立證據；不將此等同正式接入。
- 正式整合仍 BLOCKED：renderer/providers、真實舊版遷移、Win11 ACL、跨實體磁碟、自由文字及憑證服務/DPAPI 重新授權、正式更新成功與回退。修復限 F01–03，新增獨立回歸、重跑原 16 項及受影響既有測試、Linux/Windows 沙盒 CI，交新固定候選獨立複驗；不接正式主程式或更新器，不改 RC7/8、B03.0 或發布通道。B02.1 實機主線不變。

## 未完成及證據

- RC5 原 Windows 11 網路 TLS FAIL；RC7/8 Windows Server 證據已存在，實機待驗。沿用 PR #21 的 T01/T02 詳細契約（固定提交 9bf3cdc7e75094559b0034c52b62e94105c643d7），不重做無關 CI。
- B02.3 前置 B02.2：現有 RC7 更新器只允許 EXE 與 resources，禁止直接將三項包指定給不相容的舊更新器。先驗相容過渡版（保留舊包格式但支援固定指引檔名）或經批准的手動遷移；再驗三項新包、固定入口／離線修復複製指引、更新後指引版本一致及回退。僅放行指定 HTML 檔，保留安全解壓、SHA 與路徑檢查；不改公開下載指標。動態教學另案。
- 資料倉建庫 403、DR 原件缺失、歷史母體及日 K 覆蓋不足；參照 DATA_SCHEMA、DATA_SOURCES 及按需技術指引。B03.0 先測真實合法樣本並固定參數與版本，再接入 B03.1/B03.2；可與 TLS 無依賴部分獨立施工，未經驗收不接入。
- UPD 歸 B02；SAVE/CSV/PEAK 歸 B05.1–3，已有開發端修復待複驗；COVER 歸 B04.2–3、LIFE 歸 B06.3（程序、埠、長跑及異常退出）、DOC 原件歸 B03.1。AI 真實付費 API 尚待驗。分點 2330/6261 各 60 交易日目標，授權及來源未決。
- 待決：公開分發權限與簽章、歷史公布證據、動態股票母體與 400–1,000 張互斥級距、成交成本及資料授權；不得以未確認假設發布。
- 2026-11-29 產品決策：採納 [PRODUCT_SPEC.md](PRODUCT_SPEC.md) 版本路線與可攜式資料原則。v0.6.5 核心穩定化及第一個 Stable 目標；v0.6.6 進階資料與分點；v0.7.0 籌碼看盤；v0.8.0 量化研究；v0.9.0 AI 工作站；v1.0.0 公測後成熟開源產品。後續版本不等於當批施工授權；先保留舊估算及 A/B 行為。
- 歷史固定來源：[清理前 Git 樹](https://github.com/Jimmy0916-LAI/chip-screener/tree/2c4a29dcd1a075890313fd47602f63d887cc2b41)，按需查 ROADMAP.md 及 docs/ 的 VERSION_PLAN_20261127、V065_SCOPE、BUG_TRACKER、DECISIONS、UPDATE_RELEASE、VERSION_INDEX、CHANGELOG。新規格優先；未結案的舊測試不得省略。
- 證據：PR #15（RC4）、PR #19（RC7/8）、PR #21（任務契約）；Git 保存歷史。
- 檢查點：文件清理提交 e8e864e40f1cd0eeb869f8b17913731bdcf4de23（develop）、c42316d6253a003072b0239da61755be58563dbb（main）；指引來源 365cffb。完整 SOP 獨立保存。未改產品程式或 RC4 指標，未執行產品測試。

- 2026-11-29 補充技術決策：正式資料根改為 `resources/personal_data/`（取代前次暫名；不得建立雙權威根）。B02.4 落實個人 SQLite/JSON、遷移與安全更新；B03.0 驗證 Parquet+Zstd／DuckDB／SQLite 索引／GitHub 分發契約，B03.1–2 接入、B04 按已驗契約修復市場資料；v0.6.6 延伸分點歷史與 CSV／Parquet 匯入匯出。參數、效能與實際授權仍待驗，文件決策不等於實作或通過。技術細節按需讀 [AGENTS.md](AGENTS.md) 索引；當前 TLS 任務不變。

- 2026-11-29 外部資源決策：01 集保歷史（起點 2026-04-30）、04 長期日行情、05 Nanachi 成熟程式模組優先研究，詳見 [DATA_SOURCES](docs/DATA_SOURCES.md) 與 AGENTS 的按需 Skill 索引。B03.0 使用有權取得與處理的真實代表樣本；B04 依契約回補；未核實授權不得共享，未驗資料不得進正式結果。未修改外部專案、不整體搬入、不提前施工；當前 B02.1 不變。
