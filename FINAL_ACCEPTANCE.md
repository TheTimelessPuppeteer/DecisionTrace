# DecisionTrace 最終獨立驗收報告（G-004）

## 1. 驗收基本資訊

| 欄位 | 內容 |
| :--- | :--- |
| **任務編號** | `G-004`（Final Independent Acceptance） |
| **驗收目標** | PR #1 — Commit `80e3d75c4dbb13b7fbe08410ed73b1b0bce9c355`（`C-002: fix UI-01..UI-04 from Antigravity G-003 acceptance`） |
| **獨立測試套件基準** | 分支 `gemini/review` — Commit `0c802cb5839b0759497fe2d91cb22bf1767e9414`（[`tests/independent/`](tests/independent/README.md) 未作任何弱化或修改） |
| **隔離匯出方式** | 透過 `mktemp -d` + `git archive 80e3d75... \| tar -x` 匯出至獨立暫存目錄 `<isolated-temp-dir>`，未修改 Claude 工作目錄 |
| **執行環境** | macOS arm64、Python `3.14.0`（隔離 `./.venv`）、`relate-db==1.6.0`、Node.js `v22.23.1` |
| **驗收時間** | 2026-12-11（Asia/Taipei） |

---

## 2. 最終驗收結論

### **READY TO MERGE（核准合併至 `main`）**

- Claude Code 全部 **17/17** 測試於實際 `relate-db==1.6.0` 通過（`1.593s`）。
- Antigravity 獨立測試套件全部 **21/21** 測試（未弱化任何既有斷言）全數通過（相較 G-003 的 `17 PASS / 3 FAIL / 1 ERROR`，本次全部轉綠）。
- G-003 發現的 **UI-01 至 UI-04** 已逐項修復並通過額外安全與邊界核驗（包含 `GET`/`POST` 偽造 `Host`、錯誤連接埠、空 `Origin`、`localhost` 正常瀏覽器操作、百分比編碼 `%2F` ID、空圖譜與無標題 Fallback）。
- 提交的展示資料庫 `data/decisions.rl` 經唯讀驗證完整無損；**目前無任何合併阻斷問題**。

---

## 3. 實測執行總表

| 測試群組 | 測試數量 | 通過（PASS） | 失敗 / 錯誤 / 跳過 | 耗時 / 備註 |
| :--- | :---: | :---: | :---: | :--- |
| **Claude 測試套件（`test_app.py`）** | 17 | **17** | 0 / 0 / 0 | `1.593s`（含 `test_live_server` 真實 HTTP 迴圈測試） |
| **獨立基準回歸（[`tests/independent/test_baseline_tc01_tc12.py`](tests/independent/test_baseline_tc01_tc12.py)）** | 12 | **12** | 0 / 0 / 0 | `TC-01`–`TC-12` 依核准規格全數通過 |
| **獨立展示庫與 JS 渲染邊界（[`tests/independent/test_regression_and_ui.py`](tests/independent/test_regression_and_ui.py)）** | 5 | **5** | 0 / 0 / 0 | `CommittedDemoStoreTest` (1) + `WebUiJsRenderEdgeCasesTest` (4) |
| **獨立 Live Web UI HTTP 伺服器（`LiveWebUiServerTest`）** | 4 | **4** | 0 / 0 / 0 | `2.670s`（僅監聽 `127.0.0.1` 暫時埠，測試後正常關閉） |
| **額外安全與邊界核驗（`GET`/`POST` Host/Origin/Port/`%2F`）** | 9 項檢查 | **9** | 0 / 0 / 0 | 實測全數符合安全與功能預期 |
| **合計（Claude + 獨立套件）** | **38** | **38** | **0 / 0 / 0** | **100% 通過** |

---

## 4. UI-01 至 UI-04 修復驗證對照表（G-003 `8ad4560` vs G-004 `80e3d75`）

| 缺陷編號 | G-003 (`8ad4560`) 現象 | G-004 (`80e3d75`) 實測結果與證據 | 狀態 |
| :--- | :--- | :--- | :---: |
| **UI-01** `[High]` | 節點缺少 `title`（`null`）時，`ui.py` 拋出未捕獲 `TypeError: Cannot read properties of null (reading 'length')` 導致渲染崩潰 | Node.js 實測 `render(data)`：`null`/空字串標題正常顯示為 `(untitled evidence)` / `(untitled claim)` / `(untitled decision)` 並經 `esc()` HTML 轉義，不崩潰 | **FIXED & VERIFIED** |
| **UI-02** `[Medium]` | 空圖譜時產生非法 SVG `viewBox="0 0 960 -Infinity"` | Node.js 實測空圖譜輸出有限 `viewBox="0 0 960 120"` 並顯示清楚的空狀態提示訊息 | **FIXED & VERIFIED** |
| **UI-03** `[Medium — Security]` | 僅比對 `Origin == http://Host`，可透過偽造 `Host: evil.example:<port>` + `Origin: http://evil.example:<port>` 繞過防護並寫入資料庫（DNS Rebinding） | 實測：`GET /` 偽造 `Host` 回 `403`；`GET /api/report` 錯埠 `Host` 回 `403`；`POST` 偽造 `Host`+`Origin` 回 `403`；`POST` 錯埠 `Origin` 回 `403`；`POST` 空 `Origin: ""` 回 `403`；合法 `127.0.0.1:<port>` 與 `localhost:<port>` 同源操作正常回 `200` | **FIXED & VERIFIED** |
| **UI-04** `[Low]` | 未對路徑參數進行 `unquote()`，導致 `E%2099` 回傳 `400` | 實測 `POST /api/withdraw/E%2099` 與 `POST /api/withdraw/E%2F1` 皆回傳 `200`，且參數化 Cypher 注入字串仍維持安全阻擋 | **FIXED & VERIFIED** |

---

## 5. 正常操作、持久化、展示資料庫與核心圖遍歷驗證

- **正常瀏覽器與 HTTP 操作**：`GET /`（`200 text/html`）、`GET /api/report`（`200`）、同源 `POST /api/withdraw/E2`（`200`，`D1=direct`、`D2=downstream`、`D3=none`）、伺服器重啟後狀態仍持久保持、`POST /api/restore/E2`（`200`，`impact_paths == []`）全數通過。
- **展示資料庫 `data/decisions.rl` 完整性**：
  - 檔案大小：`36,864` bytes（單檔，無殘留 companion files）。
  - SHA-256：`6ba70566963a8a42cf11abe682e74439489cf5653153a67e1e0246a3a45f6355`（所有測試前後完全一致）。
  - 唯讀查驗內容：`E1..E3`（皆 `valid`）、`C1..C3`、`D1..D3`、7 條邊、`impact_paths == []`、`beyond_hop_limit == []`。
- **核心圖遍歷功能**：`8-hop` 邊界與 `beyond_hop_limit: ['D9']` 揭露、鑽石依賴與 `direct` 優先規則、循環與自環終止性、多重撤回部分還原、重複 ID 防呆與 Cypher Injection 防護全數正常。

---

## 6. 剩餘非阻斷限制與賽前提醒

以下項目依專案經理核准規格**不列為 PR #1 合併阻斷條件**，如實記錄供團隊參考：
1. **實測平台範圍**：僅於 macOS arm64、Python `3.14.0`、`relate-db==1.6.0` 完成驗證；Linux / Windows 尚未實測。
2. **既有產品範圍限制**：僅支援內建 9 節點種子圖譜（無動態新增/編輯節點指令）、狀態覆寫無不可變稽核歷史表；`decisions` 未包含 `min_hops`、`claims` 未揭露 `TC-09` 剩餘有效證據數。
3. **文件與競賽提交前提醒**：
   - `README.md` AI 揭露欄位仍包含 `"The G-003 report and test suite were not yet committed to gemini/review when this was written."`，建議於合併 PR #1 後順手更新為包含 `G-004` 的最終狀態。
   - Devpost 最終提交前仍須確認：公開 GitHub repository 已掛上 `relate` topic，並完成 1–2 分鐘 Demo 影片。
