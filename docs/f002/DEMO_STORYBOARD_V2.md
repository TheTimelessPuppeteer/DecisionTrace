# DecisionTrace 90 秒競賽展示分鏡腳本（v2 — North Star AI Team 實戰場景）

> **誠實展示原則**：本展示以 `v0.1.0`（Commit `35eda86`）真實工程紀錄與自訂 JSON 匯入功能為核心。畫面中的撤回操作必須清楚標示為 **「Simulated What-If（模擬假設演練）」**，不可宣稱團隊真實測試失效。

---

## 分鏡時程表（總長 90 秒）

| 時間 | 畫面內容（Visual） | 旁白重點（Narration / Key Message） |
| :--- | :--- | :--- |
| **0:00 – 0:12**<br>問題痛點（Hook） | 顯示多 AI 團隊決策鏈示意：ChatGPT（設計）、Claude Code（實作）、Antigravity（驗收），以及最後的「發布與 Demo 決策」。 | **「當多個 AI 與工程師共同推進專案，如果其中一項上游驗收證據突然失效，你如何立刻知道哪些下游決策必須重審？」** |
| **0:12 – 0:28**<br>匯入真實工程圖譜 | 終端機執行自訂 JSON 匯入指令，將 North Star AI Team 的 15 節點工程圖譜寫入獨立單檔 Relate 資料庫（`demo/northstar.rl`），開啟本地 `ui.py`（`127.0.0.1`）。 | **「DecisionTrace 使用 Neo4j Relate 單檔嵌入式圖資料庫——免架設伺服器、免外部 API Key。我們直接匯入這份可查證的 15 節點開發決策圖譜。」** |
| **0:28 – 0:52**<br>模擬撤回與多層爆炸半徑（核心亮點） | 畫面標註 `Simulated What-If`。於 Web UI 點選 **Withdraw `E5`**（Antigravity G-004 驗收證據）。<br>SVG 圖譜即時變色：<br>- `E5` 轉紅（`withdrawn`）<br>- `D1`（Approve PR #1）轉紅 `direct review`<br>- `D2` → `D3` → `D4` 依序亮橘 `downstream review`（3 層級聯）<br>- 獨立決策 `D5`（Devpost AI 揭露清單）維持灰色 `no withdrawal flag`。 | **「現在進行一個模擬假設演練：假設我們撤回 G-004 驗收證據 E5。Relate Cypher 即時算出爆炸半徑：PR 核准 D1 受到直接衝擊，並沿著 DEPENDS_ON 連帶影響後面三層版本與 Demo 決策；而只依賴文件規範的獨立決策 D5 完全不受波及。」** |
| **0:52 – 1:10**<br>單檔持久化、還原與邊界防護 | 關閉並重新查詢 `report` 證明單檔 `.rl` 狀態持久保存；接著點擊 **Restore `E5`**，所有旗標即時清除恢復綠/灰狀態。畫面角落帶過 8-hop `beyond_hop_limit` 說明與 `Host`/`Origin` 安全防護。 | **「所有狀態變更都寫入單一 `.rl` 檔案內建的 WAL，重開依然保留；確認問題排除後一鍵還原即可解除複審旗標。同時系統顯式揭露 8 跳追蹤上限，並在本地 UI 強制驗證 Host 與 Origin 防護。」** |
| **1:10 – 1:30**<br>工程品質與結語 | 切換至測試與 Repo 畫面：帶過 `relate-db 1.6.0` 實測通過（`v0.1.0` 38/38 + 匯入驗收）、`data/decisions.rl` 單檔、公開 GitHub repo（`relate` topic）與誠實 AI 協作揭露。 | **「DecisionTrace 不取代人類判斷，而是讓團隊在零伺服器成本下，精準看見每個決策背後的證據風險。完整程式碼、測試與 `.rl` 展示庫皆已公開於 GitHub，歡迎檢視。」** |

---

## 錄影前檢查清單（Pre-Recording Checklist）

1. **獨立副本原則**：所有 CLI / UI 演示皆使用 `demo/` 下的複製資料庫或匯入檔，絕不修改已提交的 `data/decisions.rl`。
2. **明確標示模擬情境**：剪輯或畫面字幕須註明 `E5 withdrawal is a simulated what-if demo`。
3. **真實執行畫面**：所有終端機輸出、HTTP 回應與 SVG 畫面必須來自實機執行 `relate-db==1.6.0`，不剪接偽造結果。
4. **時間控制**：嚴格控制在 80–95 秒內（符合 Devpost 1–2 分鐘要求）。
