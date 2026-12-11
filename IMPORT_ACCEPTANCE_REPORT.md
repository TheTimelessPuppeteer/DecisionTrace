# DecisionTrace 最終獨立匯入驗收報告（G-005）

> **Superseded / 已由第 7 節取代（C-006 註記）：** 第 1–6 節為 G-005 針對 PR #3 `fbb569e` 的歷史驗收紀錄，原文保留作為測試證據，未經修改。最終結論以 **第 7 節（G-006 最終整合驗收）** 為準：
> - EDGE-03 的 BiDi（`U+202E`, `Cf`）斷言已拆分為獨立 `@unittest.expectedFailure`，整合後共 **100 項測試 = 99 項一般通過 + 1 項預期失敗**。第 2、3 節的「4 PASS / 1 FAIL」與「99 項」統計已過時。
> - 錄影縮放建議以第 7.3 節實測為準（1920×1080 單鏡同框需 **70%**）。第 5 節「75%–80%」建議已過時。
> - Sections 1–6 are the historical G-005 record and are kept verbatim. Section 7 (G-006) supersedes them: 100 tests = 99 passes + 1 expected failure, and 70% zoom per §7.3.

## 1. 驗收基本資訊

| 欄位 | 內容 |
| :--- | :--- |
| **任務編號** | `G-005`（Final Independent Import Acceptance） |
| **驗收目標** | PR #3 — Commit `fbb569e328334d6f7c97d33b5706e78601de0902`（`F-001 round 3: handle any exception from the post-publish report (EDGE-05)`） |
| **獨立測試套件基準** | 分支 `gemini/import-qa`（涵蓋 `tests/independent/` 既有 21 項 + `IQ-01`–`IQ-16` + `EDGE-01`–`EDGE-05`） |
| **隔離匯出方式** | 透過 `mktemp -d` + `git archive fbb569e... \| tar -x` 匯出至獨立暫存目錄 `<isolated-temp-dir>`，未修改 Claude 工作目錄、F-002 設計文件或既有初步報告 |
| **執行環境** | macOS arm64、Python `3.14.0`（隔離 `./.venv`）、`relate-db==1.6.0`、Node.js `v22.23.1` |
| **驗收時間** | 2026-12-12（Asia/Taipei） |

---

## 2. 最終驗收結論

### **READY TO MERGE（核准合併 PR #3）**

- **Claude 全部工程測試**：**57/57 PASS**（`test_app.py` 17 項 + `test_import.py` 40 項，`0 FAIL / 0 ERROR / 0 SKIPPED`，`3.417s`）。
- **21 項原始獨立測試**：**21/21 PASS**（`TC-01`–`TC-12` 12 項 + `CommittedDemoStoreTest` 1 項 + `WebUiJsRenderEdgeCasesTest` 4 項 + `LiveWebUiServerTest` 4 項）。
- **自訂匯入核心驗收（`IQ-01`–`IQ-16`）**：**16/16 PASS**（North Star 15 節點/15 邊匯入、`S-1`/`S-2`/`S-3` 模擬情境、還原、跨程序持久化、格式/重複 ID/關係/覆寫防護/原子性/防注入與匯入後 Live Web UI 全部通過）。
- **額外邊界測試（`EDGE-01`–`EDGE-05`）**：**4 PASS / 1 FAIL / 0 ERROR / 0 SKIPPED**：
  - `EDGE-01`（`__proto__`, `constructor`, `toString`）、`EDGE-02`（強化版 `.` 與 `..` 明確回絕 `reserved` 且未建資料庫）、`EDGE-04`（檔案系統錯誤無 raw Traceback）與 `EDGE-05`（故障注入 `RuntimeError` 確認 exit `3`、stderr 清楚說明已發布但報告失敗、重開資料庫完整可讀）**全部通過**。
  - `EDGE-03`（Unicode 邊界）中合法中文/Emoji 與 C1 控制字元 `\x85`（`Cc`）皆通過；僅 BiDi override `\u202e`（Unicode `Cf` 類別）未被拒絕，列為非阻斷剩餘限制。
- **整體評估**：無任何重大安全或功能阻斷問題，PR #3 已達 **READY TO MERGE** 標準。

---

## 3. 實測執行統計總表

| 測試群組 | 總數 | PASS | FAIL | ERROR | SKIP | 備註 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Claude 工程測試（`test_app` + `test_import`）** | 57 | **57** | 0 | 0 | 0 | 含 `test_live_server` 與 `F-001` round 1–3 回歸（`3.417s`） |
| **原始獨立基準與 UI 測試（`TC-01`–`TC-12` + 9 項 UI/Demo）** | 21 | **21** | 0 | 0 | 0 | 與 `v0.1.0` 維持 100% 無退化 |
| **North Star 資料集與情境（`IQ-01`–`IQ-02`）** | 2 | **2** | 0 | 0 | 0 | `S-1`（撤回 `E5`）、`S-2`（撤回 `E2`）、`S-3`（撤回 `E6`）與還原全過 |
| **格式、重複、關係、覆寫、原子性與防注入（`IQ-03`–`IQ-15`）** | 13 | **13** | 0 | 0 | 0 | 含 `data/decisions.rl` 保護與 XSS 轉義 |
| **匯入後 Live Web UI（`IQ-16`）** | 1 | **1** | 0 | 0 | 0 | 15 `<rect>`、15 邊、零截斷、重啟持久化、`Host`/`Origin` `403` |
| **額外邊界案例（`EDGE-01`–`EDGE-05`）** | 5 | **4** | 1 | 0 | 0 | `EDGE-01/02/04/05` PASS；`EDGE-03` 因 BiDi `\u202e` (`Cf`) 未拒而 FAIL |
| **合計** | **99** | **98** | **1** | **0** | **0** | **98 項通過**；唯一 FAIL 為非阻斷之 BiDi `Cf` 邊界 |

---

## 4. 關鍵驗收項目實證摘要

1. **展示資料庫完整性（`data/decisions.rl`）**：
   - 測試前後唯讀檢查 SHA-256 維持 `6ba70566963a8a42cf11abe682e74439489cf5653153a67e1e0246a3a45f6355` 完全未變。
2. **North Star JSON（`examples/north-star-team.json`）與模擬情境**：
   - 成功匯入 15 個節點（6E / 4C / 5D）與 15 條關係，無殘留 staging 目錄。
   - **S-1（模擬撤回 `E5`）**：`D1=direct`、`D2..D4=downstream`、`D5=none`；跨程序 `report` 維持撤回，還原 `E5` 後 `impact_paths == []`。
   - **S-2（模擬撤回 `E2`）**：經 `C1` 與 `C2` 雙路徑標記 `D1=direct`、`D2..D4=downstream`、`D5=none`。
   - **S-3（模擬撤回 `E6`）**：僅 `D5=direct`，`D1..D4=none`。
3. **強化驗證 `EDGE-02`（`.` 與 `..`）與 `EDGE-05`（發布後報告失敗）**：
   - `EDGE-02`：匯入 `'.'` 與 `'..'` 明確退出非 0，stderr 包含 `reserved`、`"'.'"` 與 `"'..'"`，目標資料庫未建立且無殘留 staging。
   - `EDGE-05`：注入 `RuntimeError` 於 `app.report` 後，`app.main()` 以 exit code **`3`** 退出，stderr 明確包含 `import succeeded`、`was created`、`follow-up report failed` 與 `RuntimeError`，且以 `read_only=True` 重開資料庫可完整讀出 15 節點與 15 邊。
4. **覆寫保護、原子性與安全防護**：
   - 既有 `.rl` 與懸空 symlink 皆拒絕覆寫且原檔 SHA-256 不變；部分失敗不留下目標檔或 staging 目錄；`Host`/`Origin`/`Port` 檢驗（含 DNS Rebinding）維持全部 `403` 拒絕。

---

## 5. 真實瀏覽器視覺檢查與競賽錄影建議

> *（歷史紀錄；縮放建議已由第 7.3 節取代。）*

於獨立暫存匯入庫啟動 `ui.py`（綁定 `127.0.0.1`），透過瀏覽器實機開啟並執行 `Withdraw E5` → 檢視 → `Restore E5`：
- **視覺檢查結果**：
  - 15 個節點與 15 條邊全部正常顯示，**無任何節點標題截斷（零 `…`）**；深色模式高對比色彩區分明確（綠色 `valid`、藍色 `Claim`、紅色 `direct` / `withdrawn`、橘色 `downstream`、灰色 `no withdrawal flag`）。
  - `Withdraw E5` 後 `Impact paths` 正確列出 4 條 Relate Cypher 遍歷路徑；`Restore E5` 後全數恢復正常狀態。
- **錄影實務建議（適合競賽 90 秒錄影）**：
  1. **視窗比例與縮放**：於標準 1080p（1920×1080）螢幕下，15 節點完整頁面總高度約 `1345px`–`1479px`；**建議錄影時將瀏覽器縮放調至 `75%`–`80%`（16:9 全螢幕）**，即可讓上方 SVG 圖譜、`Evidence` 操作按鈕、`Decisions` 旗標與 `Impact paths` 表格同框完整呈現，減少上下捲動。
  2. **文字提示**：畫面中兩組斜線 `SUPPORTS` 標籤在中點有輕微文字重疊，屬純靜態佈局微瑕，不影響節點辨識與功能展示。

---

## 6. 剩餘限制（非合併阻斷）

1. **Unicode BiDi 格式字元（`Cf` 類別）**：`graph_import.py` 目前過濾控制字元 `Cc` 與孤立代理 `Cs`，尚未過濾 `\u202e` 等 `Cf` 雙向覆寫字元（`EDGE-03` 該項子斷言未通過）。因本系統為本機開發者匯入自訂 JSON 且前端全面經 HTML 轉義，不構成合併阻斷。
2. **平台與架構範圍**：僅於 macOS arm64、Python `3.14.0`、`relate-db==1.6.0` 完成實測；單寫入者架構、無歷史稽核表、`8-hop` 上限維持既有設計。
3. **競賽最終提交前待辦（與 PR #3 合併獨立）**：錄製 1–2 分鐘 Demo 影片、確認公開 GitHub repo 掛上 `relate` topic、完成 Devpost 提交。


---

## 7. G-006 最終整合驗收結果（Final Integration Acceptance）

### 7.1 整合基準與測試政策
- **整合來源**：將 `origin/main`（`e04591773e7d59a693b22756fa89c857a4ae54bd`，已包含 PR #3 `fbb569e`）常規合併至 `gemini/import-qa`（零衝突，未改動任何核心程式碼或 Schema）。
- **EDGE-03 已知限制拆分**：依專案擁有者核准之非阻斷已知限制，將 Unicode BiDi (`U+202E`, `Cf`) 斷言拆分為獨立的 `@unittest.expectedFailure` 案例 [`test_edge03_bidi_override_known_limitation`](tests/independent/test_import_acceptance.py)；其餘 `EDGE-03` 斷言（合法中文/Emoji 與 `Cc` 控制字元 `\x85` 拒絕且不建庫）維持為一般測試。**需明確聲明：`ui.py` 的 HTML escaping 僅防止 HTML/Script 注入，無法消除 Unicode 視覺欺騙（BiDi 重排）風險，且此限制並未宣稱已修復。**

### 7.2 整合後全套實測統計（`relate-db==1.6.0`、Python `3.14.0`、Node.js `v22.23.1`）
- **標準 `README` 測試指令**（`.venv/bin/python -B -m unittest -v`）：`Ran 57 tests in 3.454s` — **`OK`**（Exit Code `0`）。
- **完整整合測試指令**（`test_app` + `test_import` + `tests/independent/` 全部 3 個模組）：
  - **`Ran 100 tests in 10.398s` — `OK (expected failures=1)`**（Exit Code `0`）
  - **一般通過（Ordinary Passes）**：**99**（Claude 工程測試 `57` + 原始獨立測試 `21` + `IQ-01`–`IQ-16` `16` + 一般 `EDGE` 測試 `5`）
  - **預期失敗（Expected Failures）**：**1**（`test_edge03_bidi_override_known_limitation`）
  - **非預期失敗 / 錯誤 / 跳過 / 非預期成功**：**0 / 0 / 0 / 0**
- **展示資料庫與資料流驗證**：
  - `data/decisions.rl` SHA-256 維持 `6ba70566963a8a42cf11abe682e74439489cf5653153a67e1e0246a3a45f6355` 完好無損。
  - `examples/north-star-team.json`（15 節點 / 15 邊）之 `S-1` / `S-2` / `S-3`、撤回、還原、跨程序持久化及原始示範皆於隔離暫存目錄重測通過。

### 7.3 1920×1080 瀏覽器實機與錄影量測
- **實機操作**：於 `127.0.0.1:8780` 啟動 `ui.py` 載入匯入後之 15 節點 North Star 圖譜，`Withdraw E5` → 驗證 `D1`=`direct`、`D2..D4`=`downstream`、`D5`=`none` 與 4 條 `Impact paths` → `Restore E5` 全數恢復，測試後已關閉伺服器。
- **1920×1080 實測高度與縮放分析**：
  - `100%`：`<main>` 總高 `1478.60px`（`#graph` 底部 `818.54px`、`#evidence` 底部 `1187.37px`、`#decisions` 底部 `1094.58px`、`#paths` 底部 `1429.60px`），超出 `1080px` 視窗 `398.60px`。
  - `80%`（`1182.88px`）與 `75%`（`1108.95px`，`#paths` 卡片底部 `1083.45px`）仍會產生垂直捲動。
  - **`70%`**：`<main>` 總高 `1035.02px`（`#paths` 卡片底部 `1011.22px`），為達成四個區塊**零垂直捲動同框**的最大整檔縮放比例（理論上限 `73.04%`）；桌機版面無元素裁切，僅 `Evidence`–`Claims` 間斜線 `SUPPORTS` 標籤中點有輕微文字重疊，且 70% 下 SVG 邊標籤偏小（`~8.4px`）。建議錄影時採用 `70%` 單鏡同框或 `100%`/`80%` 分段呈現圖譜與表格以兼顧字體清晰度。

### 7.4 公開儲存庫發布就緒檢查（Repository Publication Readiness）
- **公開可見性**：`https://github.com/TheTimelessPuppeteer/DecisionTrace` 為 **Public**（HTTP `200`，免登入可完整檢視）。
- **缺失強制條件**：GitHub 儲存庫 About 區塊**尚未加上 `relate` topic**（目前 Topics 數量為 `0`），且尚缺 1–2 分鐘 Demo 影片與 Devpost 正式提交；本輪嚴格遵守限制，未自行變更任何儲存庫設定、未建立 Release/Tag 或自行合併 PR。
