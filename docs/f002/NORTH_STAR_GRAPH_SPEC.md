# North Star AI Team 決策圖譜展示資料規格（F-002 中立規格）

## 1. 設計原則與真實性聲明

- **任務來源**：DecisionTrace `F-002`（基於穩定基準 `v0.1.0` / `35eda865d0fd229c8029d8bb00afd4afcab2b8ed`）。
- **Schema-Agnostic 中立定位**：本文件定義語意完整的節點與關係規格，不綁定尚未拍板的自訂 JSON 欄位命名；待 `claude/import` 的 JSON Schema 確定後，可無損轉換為相容的 `.json` 匯入檔。
- **跨標籤全域唯一 ID**：所有節點使用全域唯一識別碼（`E1..E6`、`C1..C4`、`D1..D5`，共 **15 個節點、15 條邊**），符合 `VERIFICATION.md` 限制 #9（避免 `ui.py` 以 `id` 索引節點時產生繪圖重疊）。
- **真實性與假設隔離原則**：
  - **基準狀態（Baseline）**：100% 根據公開 GitHub 儲存庫紀錄（`https://github.com/TheTimelessPuppeteer/DecisionTrace`）、`VERIFICATION.md`、`REGRESSION_REPORT.md` 與 `FINAL_ACCEPTANCE.md` 建立，**所有 Evidence 節點初始狀態皆為 `valid`**。
  - **模擬撤回情境（Simulated What-If Scenarios）**：第 4 節之撤回操作均明確標示為 **`[SIMULATED / HYPOTHETICAL]`**，僅用於展示 DecisionTrace 的影響追蹤能力，**絕不宣稱真實測試失效**。
- **隱私與安全自檢**：不含本機絕對路徑、系統帳號名稱、email、API Key 或未公開機密。

---

## 2. 節點規格表（共 15 個節點）

### 2.1 Evidence 節點（6 筆，基準狀態全為 `valid`）

| ID | 節點標題（`title`，UI 相容精簡長度） | 基準 `status` | 負責角色 | 可查證 GitHub 來源（Commit / 檔案 / 官方規則） |
| :--- | :--- | :---: | :--- | :--- |
| `E1` | `ChatGPT prototype & Devpost rules audit` | `valid` | ChatGPT (Starward) | Commit `e1858bd`（`HANDOFF.md`, `README.md`, `app.py`, `test_app.py`）；Devpost 規則 `https://relate.devpost.com/rules` |
| `E2` | `Claude C-001 real Relate 1.6.0 verification` | `valid` | Claude Code | Commit `35949c7`, `8ad4560`（`VERIFICATION.md`, `requirements.txt` 鎖定 `relate-db==1.6.0`, 9/9 測試通過） |
| `E3` | `Antigravity G-002/G-003 independent audit` | `valid` | Antigravity | Commit `917b11f`, `0c802cb`（`INDEPENDENT_TESTS.md`, `REGRESSION_REPORT.md`, `tests/independent/`） |
| `E4` | `Claude C-002 UI-01..UI-04 fixes (17/17)` | `valid` | Claude Code | Commit `80e3d75`（`ui.py`, `test_app.py`, `VERIFICATION.md` 17/17 測試與 headless Chrome 驗證） |
| `E5` | `Antigravity G-004 acceptance (21/21)` | `valid` | Antigravity | Commit `ce54a35`（`FINAL_ACCEPTANCE.md`）；PR #2 (`35eda86`) 達成 17+21=38/38 全數通過 |
| `E6` | `README AI disclosure & pristine demo store` | `valid` | ChatGPT + Claude Code | Commit `80e3d75`, `35eda86`（`README.md`, `.gitignore`, `data/decisions.rl` SHA-256 `6ba70566...`） |

### 2.2 Claim 節點（4 筆）

| ID | 節點標題（`title`） | 語意說明與對應真實證據 |
| :--- | :--- | :--- |
| `C1` | `Relate 1.6.0 .rl persists reliably` | 單檔嵌入式 `.rl` 在 CLI、Web UI 重啟與跨行程下維持持久化，無殘留 companion files（由 `E2`, `E3` 支撐）。 |
| `C2` | `Impact traversal enforces safe bounds` | `direct` 優先於 `downstream`、8-hop 邊界與 `beyond_hop_limit` 顯式揭露、循環不重複且具 Cypher 防注入（由 `E2`, `E3` 支撐）。 |
| `C3` | `Local UI passes render & Host/Origin checks` | 空圖譜有限 `viewBox`、無標題 Fallback、XSS 轉義、`%2F` 解碼與 loopback Host/Origin 防護皆已實測通過（由 `E4`, `E5` 支撐）。 |
| `C4` | `Docs & demo store meet Devpost rules` | 公開儲存庫、可重現 `README.md`、完整 AI 揭露與未污染展示庫符合 Devpost 規範（由 `E1`, `E6` 支撐）。 |

### 2.3 Decision 節點（5 筆：4 層級聯鏈 + 1 組獨立對照決策）

| ID | 節點標題（`title`） | 角色 / 層級說明 |
| :--- | :--- | :--- |
| `D1` | `Approve PR #1 (claude/core -> main)` | 核心工程合併決策（Commit `00389fa`），直接依賴 `C1`、`C2`、`C3`。 |
| `D2` | `Tag stable release v0.1.0 (35eda86)` | 里程碑標記決策（Tag `v0.1.0` -> `35eda86`），`DEPENDS_ON` `D1`（第 1 跳下游）。 |
| `D3` | `Branch F-002 import QA off v0.1.0` | 自訂匯入驗收分支建立決策，`DEPENDS_ON` `D2`（第 2 跳下游）。 |
| `D4` | `Record final Devpost demo on v0.1.0+` | 最終競賽影片錄製決策，`DEPENDS_ON` `D3`（第 3 跳下游）。 |
| `D5` | `Publish Devpost AI disclosure checklist` | **獨立對照決策**：僅直接依賴 `C4`，與 `C1`–`C3` 及 `D1`–`D4` 完全無依賴邊相連。 |

---

## 3. 關係規格表（共 15 條邊）

嚴格遵循現行 Relate Schema：`(Evidence)-[:SUPPORTS]->(Claim)`、`(Decision)-[:RELIES_ON]->(Claim)`、`(Decision)-[:DEPENDS_ON]->(Decision)`。

| 類別 | 數量 | 邊清單（`source -> target`） |
| :--- | :---: | :--- |
| `SUPPORTS` | 8 | `E2->C1`, `E3->C1`, `E2->C2`, `E3->C2`, `E4->C3`, `E5->C3`, `E1->C4`, `E6->C4` |
| `RELIES_ON` | 4 | `D1->C1`, `D1->C2`, `D1->C3`, `D5->C4` |
| `DEPENDS_ON` | 3 | `D2->D1`, `D3->D2`, `D4->D3` |

---

## 4. 假設性模擬撤回情境（`[SIMULATED / HYPOTHETICAL]`）

> **重要聲明**：以下情境均為**假設性模擬演練（What-If Analysis）**，用於驗證圖譜遍歷與展示系統功能；**並非真實測試失效紀錄**（真實 `v0.1.0` 38/38 測試仍全部為 PASS）。

### 情境 S-1（主展示案例 — `[SIMULATED]` 撤回 `E5`）
- **假設前提**：模擬「事後發現某瀏覽器 header 邊界條件需重審」而暫時撤回 `E5`（`Antigravity G-004 acceptance (21/21)`）。
- **預期圖遍歷結果**：
  - `D1`：`impact = "direct"`（`REVIEW REQUIRED (DIRECT)`），即使 `E4` 仍為 `valid`，系統依保守原則仍標記 `D1` 需人工複審。
  - `D2`、`D3`、`D4`：`impact = "downstream"`（`REVIEW REQUIRED (DOWNSTREAM)`），展現 1 / 2 / 3 跳多層級聯爆炸半徑。
  - `D5`：`impact = "none"`（`NO WITHDRAWAL FLAG`），驗證獨立決策對照組不受無關證據波及。
  - `beyond_hop_limit`：`[]`。

### 情境 S-2（多主張聚合案例 — `[SIMULATED]` 撤回 `E2`）
- **假設前提**：模擬「跨平台測試發現 Relate 實機相容問題」而暫時撤回 `E2`（`Claude C-001 real Relate 1.6.0 verification`）。
- **預期圖遍歷結果**：
  - `impact_paths` 經由 `(E2->C1<-D1)` 與 `(E2->C2<-D1)` 兩條路徑匯聚於 `D1`，再往下延伸至 `D2`、`D3`、`D4`。
  - `D1` = `direct`，`D2..D4` = `downstream`，`D5` = `none`（無重複決策列）。

### 情境 S-3（對照組反向隔離 — `[SIMULATED]` 撤回 `E6`）
- **假設前提**：模擬「須修訂 README AI 揭露措辭」而暫時撤回 `E6`。
- **預期圖遍歷結果**：
  - 僅 `D5` 標記為 `direct`（`REVIEW REQUIRED (DIRECT)`）。
  - `D1`、`D2`、`D3`、`D4` 全部維持 `none`（`NO WITHDRAWAL FLAG`）。

---

## 5. 轉換為 Claude JSON Import Schema 的介面規範

待 `claude/import` 確定 JSON Schema 後，依下列對應規則無損轉換為測試與展示用 `.json`：
- **Node 對應**：
  - `Evidence`：必填 `id`, `title`, `status`（`valid` | `withdrawn`）；若有擴充屬性欄位可選擇性附帶 `source_ref`（GitHub SHA / 檔名）或省略以相容嚴格白名單 Schema。
  - `Claim`：必填 `id`, `title`。
  - `Decision`：必填 `id`, `title`。
- **Edge 對應**：必填 `source`, `relation`（`SUPPORTS` | `RELIES_ON` | `DEPENDS_ON`）, `target`。
- **驗證規則**：轉換後的 JSON 必須通過 `IMPORT_ACCEPTANCE_SPEC.md` 定義之 `IQ-01` 與 `IQ-16` 端對端驗證。
