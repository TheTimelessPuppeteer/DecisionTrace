# DecisionTrace 90 秒競賽展示分鏡腳本（v2 — 雙語旁白與實機 UI 對齊版）

> **誠實與精準展示原則**：
> 1. 所有畫面動作必須嚴格對應 `ui.py` 實際靜態 SVG / 表格重新渲染行為（點擊按鈕發送 `POST` 後整張圖即時重新繪製：節點矩形依 `--ok` / `--bad` / `--warn` / `--muted` 切換顏色，邊線維持 `--line`；**不得宣稱系統具備尚未實作的動畫或逐步亮燈特效**）。
> 2. 畫面中的撤回操作必須清楚標註 **`Simulated What-If Demo`**，不可宣稱團隊真實測試失效。
> 3. 旁白與字幕中的測試通過數字必須以**錄影時最終驗收通過結果（`[FINAL_VERIFIED_TEST_COUNT]`）**為準，不得引用未定稿數字。

---

## 分鏡時程表（總長 90 秒）

| 時間 | 畫面內容（實際 `ui.py` / CLI 行為） | English Narration (VO) | 繁體中文字幕 |
| :--- | :--- | :--- | :--- |
| **0:00 – 0:12**<br>問題痛點 | 顯示專案標題與說明：多 AI 團隊（ChatGPT / Claude Code / Antigravity）如何追蹤上游證據與下游決策之間的相依關係。 | *"When multiple AI agents and engineers collaborate on a release, how do you know which downstream decisions need review if one piece of evidence is withdrawn?"* | 「當多個 AI 與工程師協作開發時，如果其中一項上游證據被撤回，如何立刻找出所有需要重審的下游決策？」 |
| **0:12 – 0:28**<br>匯入 North Star 展示圖譜 | 終端機執行：<br>`python app.py --db demo/northstar.rl import-json examples/north-star-team.json`<br>接著啟動 `python ui.py --db demo/northstar.rl` 並開啟 `http://127.0.0.1:8000`，顯示 15 個節點與 15 條邊（`D4`/`D5` 標示為 `Plan:`，所有證據皆為綠色 `valid`）。 | *"DecisionTrace stores this in a single-file embedded graph using Relate by Neo4j—no server, no API keys. Here we import a 15-node demonstration dataset modeled on DecisionTrace's public GitHub development history, including two planned next-step decisions; every withdrawal you'll see is simulated."* | 「DecisionTrace 使用 Relate by Neo4j 單檔嵌入式圖資料庫，免架伺服器也免 API Key。這裡匯入以 DecisionTrace 公開 GitHub 開發歷史為模型的 15 節點展示資料集（含兩項規劃決策），畫面中的撤回皆為模擬。」 |
| **0:28 – 0:52**<br>模擬撤回與影響範圍（`Simulated What-If`） | 畫面右上角顯示字幕 `Simulated What-If Demo`。<br>在 Evidence 表格點擊 `E5` 的 **Withdraw** 按鈕（發送 `POST /api/withdraw/E5`）。<br>UI 即時重新繪製 SVG 與表格：<br>- `E5` 轉紅（`withdrawn`）<br>- `D1` 轉紅標記 `review: direct`<br>- `D2`、`D3`、`D4` 轉橘標記 `review: downstream`<br>- 獨立對照決策 `D5` 維持灰色 `no withdrawal flag`<br>- 下方 `Impact paths` 表列出所有 Relate Cypher 遍歷路徑。 | *"Now, as a simulated what-if exercise, let's withdraw acceptance evidence E5. A single Cypher traversal in Relate immediately re-renders the impact: merging PR #1 is flagged direct, three chained release and demo decisions turn downstream, while our modeled control branch D5 stays untouched."* | 「現在進行模擬假設演練：假設撤回驗收證據 E5。Relate Cypher 查詢立即重繪影響範圍：D1 標為直接衝擊，後續三層規劃決策轉為下游複審，而獨立對照決策 D5 完全不受影響。」 |
| **0:52 – 1:10**<br>單檔持久化、還原與防護 | 終端機執行 `python app.py --db demo/northstar.rl report` 驗證撤回狀態已持久寫入單檔 `.rl`；回到瀏覽器點擊 `E5` 的 **Restore**（`POST /api/restore/E5`），全圖恢復綠/灰狀態。同時帶過畫面上方的 `8-hop` 上限說明。 | *"Every state change persists in the single `.rl` file across processes. Restoring E5 clears those flags, while the UI transparently discloses the 8-hop traversal bound and validates loopback Host and Origin headers."* | 「每次變更都會持久保存在單一 `.rl` 檔案中。還原 E5 即可清除旗標；系統同時公開揭露 8 跳遍歷上限，並驗證本機 Host 與 Origin 防護。」 |
| **1:10 – 1:30**<br>實測品質與結語 | 切換至終端機測試畫面與 GitHub Repository：帶過 `relate-db 1.6.0` 最終整合驗收結果（`100 tests: 99 passing + 1 documented expected failure`）、未改動的 `data/decisions.rl`、`relate` topic 與誠實 AI 協作揭露。 | *"99 passing checks and 1 documented expected failure—100 tests total—run against real Relate 1.6.0, keeping our committed demo store untouched. DecisionTrace doesn't replace human judgment—it makes the blast radius visible."* | 「這 100 項測試（99 項通過與 1 項已知預期限制）皆在真實 Relate 1.6.0 上驗證，且不污染展示庫。DecisionTrace 不取代人類判斷，而是讓影響半徑一目了然。」 |

---

## 錄影前確認清單
1. 所有操作一律使用 `demo/` 複本，確保 `data/decisions.rl` 維持原始 SHA-256。
2. 已更新為 G-006 最終整合實測總數：**100 項**（99 項一般通過 + 1 項業主核准之 Unicode BiDi `Cf` `@unittest.expectedFailure`；0 項非預期失敗/錯誤/跳過）。
3. 1920×1080 實機量測建議：全頁同框零捲動需設瀏覽器縮放為 **70%**（`<main>` 高 `1035.02px`）；若欲兼顧 SVG 邊標籤清晰度，亦可採用 100% / 80% 上下兩段鏡位。
4. 確認字幕與口白明確區分「以公開 GitHub 開發歷史為模型的紀錄（`E1`–`E6`、`D1`–`D3`）」、「規劃中決策（`D4`–`D5`）」與「模擬撤回演練（`E5`）」。
