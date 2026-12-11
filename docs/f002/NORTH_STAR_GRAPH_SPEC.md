# North Star AI Team 決策圖譜展示資料規格（F-002）

> **已轉換為相容 JSON**：[`examples/north-star-team.json`](../../examples/north-star-team.json)（`decisiontrace.graph` version `1`）
> **詳細 GitHub 溯源與事實依據**：[`docs/f002/NORTH_STAR_PROVENANCE.md`](NORTH_STAR_PROVENANCE.md)

> **Dataset description (owner-approved, C-006):** A demonstration dataset modeled on DecisionTrace's public GitHub development history, with simulated evidence-withdrawal scenarios.
> 中文：以 DecisionTrace 公開 GitHub 開發歷史為模型的展示資料集，證據撤回情境皆為模擬。

## 1. 設計原則與真實性聲明

- **規模與唯一性**：15 個節點（`E1..E6`、`C1..C4`、`D1..D5`）與 15 條邊（`SUPPORTS` 8、`RELIES_ON` 4、`DEPENDS_ON` 3），跨標籤 ID 全域唯一，且所有標題皆控制在 **26 字元以內**，確保 `ui.py`（上限 28 字元）完整顯示不截斷。
- **嚴謹聲明**：
  - `C4` 僅主張「文件與 demo 副本機制已備妥」（`Docs & demo copy prepared`），不宣稱已完成尚未執行的 Devpost 影片或提交合規。
  - `D4`（`Plan: record final demo`）與 `D5`（`Plan: publish AI checklist`）明確標示為**規劃中的決策（Planned）**。
  - `D5` 為**展示用獨立對照模型**（僅 `RELIES_ON -> C4`），用於示範無關路徑隔離，不宣稱真實工程決策完全互不依賴。
  - 基準狀態所有 `Evidence` 皆為 `valid`；第 4 節撤回情境均屬 **`[SIMULATED / HYPOTHETICAL]`**，不代表真實測試失效。

---

## 2. 節點與關係總覽（15 節點、15 邊）

### Evidence（6 筆，皆 `valid`）
- `E1`: `ChatGPT prototype & plan`
- `E2`: `Claude C-001 Relate 1.6.0`
- `E3`: `Gemini G-002/003 QA audit`
- `E4`: `Claude C-002 UI fix 17/17`
- `E5`: `Gemini G-004 accept 21/21`
- `E6`: `README & demo store check`

### Claim（4 筆）
- `C1`: `Relate .rl persists well`
- `C2`: `Traversal bounds verified`
- `C3`: `UI render & Host/Origin OK`
- `C4`: `Docs & demo copy prepared`

### Decision（5 筆）
- `D1`: `Merge PR #1 (claude/core)`
- `D2`: `Tag v0.1.0 (35eda86)`
- `D3`: `Start F-002 import QA`
- `D4`: `Plan: record final demo`（規劃中）
- `D5`: `Plan: publish AI checklist`（規劃中／獨立對照模型）

### Relationships（15 條，`{"type", "from", "to"}`）
- `SUPPORTS` (8): `E2->C1`, `E3->C1`, `E2->C2`, `E3->C2`, `E4->C3`, `E5->C3`, `E1->C4`, `E6->C4`
- `RELIES_ON` (4): `D1->C1`, `D1->C2`, `D1->C3`, `D5->C4`
- `DEPENDS_ON` (3): `D2->D1`, `D3->D2`, `D4->D3`

---

## 3. 假設性模擬撤回情境（`[SIMULATED / HYPOTHETICAL]`）

- **S-1（模擬撤回 `E5`）**：`D1` = `direct`（保守旗標，即使 `E4` 仍 `valid`），`D2` / `D3` / `D4` = `downstream`（1–3 跳），`D5` = `none`。
- **S-2（模擬撤回 `E2`）**：經由 `C1` 與 `C2` 雙路徑匯聚於 `D1`（`direct`），`D2..D4` = `downstream`，`D5` = `none`。
- **S-3（模擬撤回 `E6`）**：僅 `D5` = `direct`，`D1..D4` = `none`。
