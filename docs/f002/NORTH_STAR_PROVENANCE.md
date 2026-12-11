# North Star AI Team 展示資料集來源與事實依據（Provenance）

本文件記錄 [`examples/north-star-team.json`](../../examples/north-star-team.json) 中所有 15 個節點與 15 條關係之可查證 GitHub 來源、事實依據與模型邊界聲明（因 `decisiontrace.graph` v1 Schema 嚴格禁止額外屬性，故溯源資訊獨立保存於本文件）。

> **Dataset description (owner-approved, C-006):** A demonstration dataset modeled on DecisionTrace's public GitHub development history, with simulated evidence-withdrawal scenarios.
> 中文：以 DecisionTrace 公開 GitHub 開發歷史為模型的展示資料集，證據撤回情境皆為模擬。

- **基準儲存庫**：`https://github.com/TheTimelessPuppeteer/DecisionTrace`
- **基準標籤 / Commit**：`v0.1.0` (`35eda865d0fd229c8029d8bb00afd4afcab2b8ed`)

---

## 1. Evidence 節點來源對照（基準狀態皆為 `valid`）

| ID | JSON `title` | 負責角色 | 可查證 GitHub Commit / PR / 檔案依據 |
| :--- | :--- | :--- | :--- |
| `E1` | `ChatGPT prototype & plan` | ChatGPT (Starward) | Commit `e1858bd`（初始 `app.py`、`test_app.py`、`HANDOFF.md`、`README.md`；Devpost 官方規則參考 `https://relate.devpost.com/rules`） |
| `E2` | `Claude C-001 Relate 1.6.0` | Claude Code | Commit `35949c7`、`8ad4560`（`VERIFICATION.md` 實測 `relate-db==1.6.0`、9/9 測試通過、`requirements.txt` 鎖版） |
| `E3` | `Gemini G-002/003 QA audit` | Antigravity | Commit `917b11f`、`0c802cb`（`INDEPENDENT_TESTS.md`、`REGRESSION_REPORT.md`、`tests/independent/`） |
| `E4` | `Claude C-002 UI fix 17/17` | Claude Code | Commit `80e3d75`（`ui.py`、`test_app.py`、`VERIFICATION.md` 17/17 測試與 headless Chrome 實測） |
| `E5` | `Gemini G-004 accept 21/21` | Antigravity | Commit `ce54a35`（`FINAL_ACCEPTANCE.md`）；PR #2 (`35eda86`) 達成 17+21=38/38 全數通過 |
| `E6` | `README & demo store check` | ChatGPT + Claude Code | Commit `80e3d75`、`35eda86`（`README.md`、`demo/` 複製工作流、`.gitignore`、`data/decisions.rl` SHA-256 `6ba70566963a8a42cf11abe682e74439489cf5653153a67e1e0246a3a45f6355`） |

---

## 2. Claim 與 Decision 節點事實邊界說明

| ID | JSON `title` | 事實依據與模型邊界聲明 |
| :--- | :--- | :--- |
| `C1` | `Relate .rl persists well` | 已由 `E2` 與 `E3` 實證跨程序 CLI 與 Web UI 重啟持久化。 |
| `C2` | `Traversal bounds verified` | 已由 `E2` 與 `E3` 實證 `direct` 優先、8-hop `beyond_hop_limit` 揭露、循環去重與參數化防注入。 |
| `C3` | `UI render & Host/Origin OK` | 已由 `E4` 與 `E5` 實證空圖譜 `viewBox`、無標題 Fallback、XSS 轉義、`%2F` 解碼與 loopback Host/Origin 防護。 |
| `C4` | `Docs & demo copy prepared` | **審慎範圍聲明**：僅主張「文件與獨立 demo 副本機制已備妥」（不誇大為已完成所有 Devpost 競賽合規項目，因 Demo 影片、公開 `relate` topic 與最終提交尚未完成）。 |
| `D1` | `Merge PR #1 (claude/core)` | **已完成決策**：PR #1 合併至 `main`（Commit `00389fa`）。 |
| `D2` | `Tag v0.1.0 (35eda86)` | **已完成決策**：Tag `v0.1.0` 指向 `35eda865d0fd229c8029d8bb00afd4afcab2b8ed`。 |
| `D3` | `Start F-002 import QA` | **已完成決策**：於 `v0.1.0` 建立 `gemini/import-qa` 啟動 F-002。 |
| `D4` | `Plan: record final demo` | **規劃中的決策（Planned）**：尚未執行最終 Demo 錄影。 |
| `D5` | `Plan: publish AI checklist` | **規劃中的決策（Planned）+ 展示用對照模型**：僅連結 `C4`，屬於為展示「無關決策不受波及」而建立的獨立對照分支，**不代表真實工程決策之間完全互不依賴**。 |

---

## 3. 模擬撤回情境聲明（`[SIMULATED / HYPOTHETICAL]`）

- **S-1（模擬撤回 `E5`）**、**S-2（模擬撤回 `E2`）**、**S-3（模擬撤回 `E6`）** 皆為**假設性模擬演練**，用於驗證圖譜影響傳播；**真實 `v0.1.0` 測試結果仍為全數通過**。
