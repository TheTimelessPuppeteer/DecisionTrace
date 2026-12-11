# DecisionTrace 獨立技術審查與品質保證報告（G-001）

## 1. 審查基本資訊（Metadata & Baseline）

| 欄位 | 內容 |
| :--- | :--- |
| **任務編號** | `G-001` |
| **審查角色** | Antigravity（獨立技術審查、測試與品質保證工程師 — North Star AI Team） |
| **專案 / 競賽** | DecisionTrace（暫定名稱） / Relate by Neo4j Hackathon（Devpost） |
| **審查時間** | 2026-12-11（Asia/Taipei；距離官方截止 `2026-12-12 10:00 Asia/Taipei` / `2026-12-11 18:00 PST` 約 13 小時） |
| **工作目錄** | `/Users/qishaowei/Desktop/DecisionTrace-Gemini`（Git worktree，`.git` 指向 `/Users/qishaowei/Desktop/DecisionTrace/.git/worktrees/DecisionTrace-Gemini`） |
| **工作分支** | `gemini/review` |
| **審查基準版本（Commit SHA）** | `e1858bd4c373589e1b8e215379694e190a590292`（`Initial DecisionTrace prototype`，`2026-12-11 20:32:45 +0800`） |
| **分支同步狀態** | `gemini/review`、`main`、`origin/main`、`claude/core` 目前皆指向同一基準提交 `e1858bd`；Claude Code 尚未於 `claude/core` 提交新變更。 |
| **審查檔案清單** | `HANDOFF.md`（19 行）、`README.md`（43 行）、`app.py`（81 行）、`test_app.py`（28 行）、`requirements.txt`（1 行）、`.gitignore`（4 行） |

> **審查原則聲明**：本報告嚴格區分**已實測驗證的事實（Verified Facts）**與**尚未實測的假設/風險（Unverified Assumptions）**。因目前尚未取得安裝 `relate-db` 套件的批准，所有涉及 `relate` 執行期行為與 Cypher 查詢結果之項目，均明確標示為「待驗證」，絕不標記為已通過。

---

## 2. 專案目標、系統架構與資料流程摘要

### 2.1 產品目標
DecisionTrace 旨在追蹤「當支撐某個主張（`Claim`）的證據（`Evidence`）被撤回（`withdrawn`）時，哪些直接依賴該主張的決策（`direct`）與下游相依決策（`downstream`）需要人工複審（`REVIEW REQUIRED`）」。
- 系統定位為**影響範圍（blast radius）偵測器**：不自動判定主張真偽，也不自動撤銷決策。
- 採保守旗標策略：即使同一主張仍有其他有效證據，只要有一筆支撐證據被撤回，仍會標記為需要複審；沒有撤回旗標不代表決策本身正確。

### 2.2 目前圖譜結構（Schema）
- **節點標籤與屬性**：
  - `Evidence {id, title, status}`（`status` 允許值：`'valid'`、`'withdrawn'`）
  - `Claim {id, title}`
  - `Decision {id, title}`
- **關係類型**：
  - `(Evidence)-[:SUPPORTS]->(Claim)`
  - `(Decision)-[:RELIES_ON]->(Claim)`
  - `(Decision)-[:DEPENDS_ON]->(Decision)`
- **內建合成範例（`SEED`，共 9 節點、7 條邊）**：
  - `E1 -[:SUPPORTS]-> C1 <-[:RELIES_ON]- D1`
  - `E2 -[:SUPPORTS]-> C2 <-[:RELIES_ON]- D1`
  - `E3 -[:SUPPORTS]-> C3 <-[:RELIES_ON]- D3`
  - `D2 -[:DEPENDS_ON]-> D1`

### 2.3 系統架構與資料流程
- **執行介面**：單一 Python CLI 腳本 [`app.py`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/app.py)，透過 `argparse` 提供四個子指令：`init`、`report`、`withdraw <evidence_id>`、`restore <evidence_id>`，以及全域參數 `--db`（預設 `data/decisions.rl`）。
- **資料流**：
  1. 解析 CLI 參數 → 延遲匯入 `import relate`（`app.py:71`）。
  2. 建立資料庫父目錄（`args.db.parent.mkdir(parents=True, exist_ok=True)`）。
  3. 透過 `with relate.connect(str(args.db)) as conn:` 開啟嵌入式單檔資料庫。
  4. **無條件呼叫 `seed(conn)`**：若圖譜節點總數為 0，則寫入 9 筆合成範例資料。
  5. 若指令為 `withdraw` 或 `restore`，呼叫 `set_status(conn, args.evidence_id, ...)` 更新 `Evidence.status`。
  6. 呼叫 `report(conn)` 執行 `IMPACT`、`EVIDENCE`、`CLAIMS`、`DECISIONS`、`EDGES` 五項查詢，並將完整 JSON 印出至 `stdout`。
- **現況缺口**：目前無 Web/圖形化 UI、無 Agent/MCP 整合介面、無新增/編輯節點與邊的 CLI 指令、無事件稽核歷史表。

---

## 3. Neo4j / Cypher / Relate 整合深度審查

本節將檢查項目明確劃分為 **[靜態與官方文件比對]** 與 **[尚未執行驗證（需實裝 `relate-db`）]**。

### 3.1 `relate-db` 套件與 Python 版本相容性
- **[靜態與官方文件比對]**：
  - Relate 官方 Python 快速入門（`https://relatedb.ai/docs/get-started/python/`）指出 PyPI 套件名稱為 `relate-db`，匯入名稱為 `relate`，支援 Python 3.9+。
  - PyPI 發行採用 `cp39-abi3` 穩定 ABI wheel，理論上單一 wheel 可涵蓋 Python 3.9 至 3.14+。
  - 本機環境檢查：預設 `python3` 為 `3.14.0`（`/Library/Frameworks/Python.framework/Versions/3.14/bin/python3`），另安裝有 Homebrew `3.10.22`、`3.12.14`、`3.14.6` 及系統 `/usr/bin/python3` (`3.9.6`)，但**所有直譯器皆未安裝 `relate-db`**。
  - [`requirements.txt`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/requirements.txt) 僅寫 `relate-db`，**未鎖定版本號（unpinned）**，違反可重現性與 [`HANDOFF.md`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/HANDOFF.md) 第 6 行的要求。
- **[尚未執行驗證]**：本機 macOS 架構下 `pip install relate-db` 是否存在可用 wheel、實際安裝版本為何、於 Python 3.14 或 3.12 能否正常匯入。

### 3.2 Python API 呼叫相容性風險（`app.py`）
- **[靜態與官方文件比對]**：
  1. `rows(conn, query, params=None)`（`app.py:35-36`）：
     ```python
     def rows(conn, query, params=None):
         return [dict(row) for row in conn.execute(query, params)]
     ```
     當呼叫 `rows(conn, IMPACT)`（不傳 `params`）時，程式碼會將 `None` 作為**位置參數**傳給 `conn.execute(query, None)`。官方文件範例大多為 `conn.execute(query)` 或 `conn.execute(query, params={...})` / `db.execute(query, {...})`。若 `relate-db` 底層 Rust/PyO3 綁定要求第二個參數必須為 `dict` 而非 `None`，呼叫不帶參數的查詢將直接拋出 `TypeError`（**高風險**）。
  2. `dict(row)` 與 `.single()`（`app.py:36, 40`）：
     官方文件指出 `relate.Record` 為 Python `dict` 的子類並提供 `.data()` / `.to_dict()` 方法；`conn.execute(...).single()` 亦為官方記載的單筆存取介面。但 `dict(row)` 轉換行為與 `result.single()['n']` 的鍵值存取仍需在目標版本實機驗證。
  3. 單檔持久化與交易提交（`app.py:73`）：
     程式碼使用 `with relate.connect(str(args.db)) as conn:` 且未顯式呼叫 `conn.commit()`。官方文件記載單語句預設為 auto-commit，且 `.rl` 單檔整合 WAL 與 checkpoint。
- **[尚未執行驗證]**：`conn.execute(query, None)` 是否報錯、`dict(row)` 與 `.single()` 是否正常運作、`with relate.connect(...)` 退出後單檔 `.rl` 是否自動完成 checkpoint（抑或會產生必須一併檢查/處理的 `.wal` / `.lock` 等 companion files）。

### 3.3 Cypher 語法與 Relate 方言相容性（`app.py:8-32`）
- **[靜態與官方文件比對]**：
  - `IMPACT` 查詢（`app.py:24-30`）：
    ```cypher
    MATCH (e:Evidence)-[:SUPPORTS]->(c:Claim)<-[:RELIES_ON]-(direct:Decision)
    MATCH (affected:Decision)-[:DEPENDS_ON*0..8]->(direct)
    WHERE e.status = 'withdrawn'
    RETURN DISTINCT e.id AS evidence, c.id AS claim, direct.id AS direct, affected.id AS affected
    ORDER BY evidence, claim, direct, affected
    ```
  - 官方文件顯示 Relate 支援 Cypher 25 / openCypher 與可變長度路徑（如 `[:DEPENDS_ON*0..12]` 及 `->{0,12}`）。
  - **查詢結構問題**：`WHERE e.status = 'withdrawn'` 被放在第二個 `MATCH`（可變長度展開）之後，而非第一個 `MATCH` 之後。若查詢規劃器（query planner）未自動將過濾條件下推（predicate pushdown），則會先對所有 `valid` 證據與所有決策展開 0–8 跳路徑後才過濾。
- **[尚未執行驗證]**：Relate 是否完整支援單一多行 `CREATE` 語句（`SEED`）、`[:DEPENDS_ON*0..8]` 零跳自我匹配（`affected == direct`）、`type(r)` 與 `ORDER BY` 別名排序。

---

## 4. 發現的問題、證據與嚴重程度（Defect & Risk Register）

| 編號 | 嚴重程度 | 類別 | 問題摘要與精確證據 | 潛在影響 |
| :--- | :--- | :--- | :--- | :--- |
| **F-01** | **Critical**（競賽阻斷） | 執行驗證與交付物缺失 | `test_app.py` 執行失敗（`ModuleNotFoundError: No module named 'relate'`）；`data/decisions.rl` 尚不存在（`DEFAULT_DB exists: False`）；[`README.md:29,35`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/README.md#L29-L35) 亦明載預期結果尚未驗證。 | 直接違反 Devpost 必備條件（可運作的 Relate 程式 + 可供評審檢視的持久化 store），且佔 25% 的 Functionality 分數無法得分。 |
| **F-02** | **High** | API 相容性風險 | [`app.py:35-36, 40`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/app.py#L35-L40) 的 `rows()` 將 `params=None` 作為位置參數傳入 `conn.execute(query, params)`，並假設 `dict(row)` 與 `.single()` 介面行為。 | 若 PyO3 綁定不接受 `None` 位置參數，所有無參數查詢（`EVIDENCE`、`DECISIONS`、`IMPACT`、`EDGES`、`CLAIMS`）將在執行期立即崩潰。 |
| **F-03** | **High** | 資料完整性 / 讀取副作用 | [`app.py:39-41, 73-77`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/app.py#L39-L41) 中，`main()` 無論執行哪個子指令（包含唯讀的 `report`）都會呼叫 `seed(conn)`。執行 `python app.py --db new.rl report` 會建立新資料庫並寫入 9 筆展示資料；且 `seed()` 僅檢查 `count(n) == 0`，無法偵測部分損毀或非相容圖譜。 | 唯讀查詢產生寫入副作用，容易誤建測試/展示資料或掩蓋資料庫尚未初始化的錯誤。 |
| **F-04** | **High** | 圖譜遍歷與演算法缺陷 | [`app.py:24-30, 53-58`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/app.py#L24-L30) 對比 [`README.md:29`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/README.md#L29) 與 [`HANDOFF.md:6`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/HANDOFF.md#L6)：<br>1. **8-hop 靜默截斷**：深度 ≥ 9 跳的下游決策會被靜默標記為 `NO WITHDRAWAL FLAG`，無任何 `depth_limit_reached` 或截斷警告。<br>2. **缺少 `direct` vs `downstream` 標記與跳數**：`decisions` 陣列僅輸出 `REVIEW REQUIRED` / `NO WITHDRAWAL FLAG`，未輸出影響類型或最短跳數 `min_hops`。<br>3. **多重路徑歧義**：若同一決策同時直接依賴 Claim 且透過 `DEPENDS_ON` 間接依賴其他受影響決策，或存在鑽石依賴（Diamond DAG），`impact_paths` 會回傳多筆組合，單靠單筆列無法判別主要影響層級。<br>4. **密圖 / 循環風險**：雖依 Cypher 邊唯一性理論上會終止，但尚未於 Relate 實測循環依賴（`D1->D2->D1`）與路徑展開效能。 | 可能造成嚴重的 False Negative（深層決策漏報），且輸出結構未達團隊交付規格中對 `direct` / `downstream` 旗標的要求。 |
| **F-05** | **High** | 語意與產品完整度 | [`app.py:8-21, 50, 53-58`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/app.py#L8-L21) 與 [`README.md:35`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/README.md#L35)：<br>1. 僅支援寫死的 9 節點種子資料，無 CLI 指令可新增 Evidence / Claim / Decision / Dependency。<br>2. `SET e.status = $status` 直接覆寫狀態，缺乏時間戳記、撤回原因與歷史事件紀錄（`restore` 後痕跡完全消失，與「DecisionTrace」命名精神落差大）。<br>3. `report()` 未揭露各 Claim 剩餘有效證據數（`valid_evidence_count`），審查者無法區分「完全無有效證據」與「尚有替代有效證據」。<br>4. 無決策已複審狀態（`review_status`），亦未提示孤立無證據（ungrounded）的 Claim。 | 在競賽評分「Relate and connected context (30%)」與「Usefulness (20%)」上表現受限，難以說服評審其具備真實工作流價值。 |
| **F-06** | **Medium** | Cypher 查詢效率與可讀性 | [`app.py:25-27`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/app.py#L25-L27) 將 `WHERE e.status = 'withdrawn'` 置於第二個 `MATCH` 之後。 | 可能導致引擎先對所有有效證據展開 `*0..8` 路徑後才過濾，降低大型圖譜查詢效率與語意清晰度。 |
| **F-07** | **Medium** | 依賴與可重現性 | [`requirements.txt:1`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/requirements.txt#L1) 僅包含 `relate-db`，未鎖定版本。 | 未來套件升級可能破壞相容性，無法保證評審端重現與開發時完全一致的環境。 |
| **F-08** | **Medium** | 測試覆蓋嚴重不足 | [`test_app.py:1-28`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/test_app.py#L1-L28) 僅有 1 個測試函式 `test_persistence_and_impact`，完全未測 CLI (`main()`)、無效狀態、重複 ID、鑽石依賴、循環依賴、8/9 hop 邊界、多重證據、部分還原、Cypher Injection、還原後重開持久化及 companion files 檢查。 | 無法提供足夠的回歸防護與品質保證證據。 |
| **F-09** | **Low** | 決定性排序與 Schema 邊界 | 1. `EDGES`（[`app.py:31`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/app.py#L31)）為 `ORDER BY source, target`，未包含 `relation`，若兩節點間有多種關係，輸出順序可能不確定；且未限定節點標籤。<br>2. `set_status`（[`app.py:47-50`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/app.py#L47-L50)）讀與寫分兩句非原子執行，且對資料庫未建立 `id` 唯一性約束；重複將已撤回的證據設為 `withdrawn` 亦無提示。 | 邊緣情況下 JSON 輸出順序不穩定或產生非預期重複操作。 |
| **F-10** | **Low** | 安全與輸入健壯性 | **正面肯定**：`set_status` 使用參數化查詢（`$id`、`$status`），有效防範字串拼接型 Cypher Injection。<br>**待補強點**：`--db ""` 會被 `Path("")` 解析為當前目錄 `.`，可能誤開當前工作目錄；缺乏對無寫入權限或損毀 `.rl` 檔案的友善錯誤處理；無 `evidence_id` 格式/長度檢查。 | 使用者誤傳空路徑或損毀檔案時會出現未處理的 Python Traceback。 |

---

## 5. 競賽要求差距分析與可查證官方來源

### 5.1 可查證官方來源
1. **Devpost 競賽主頁與官方規則**：`https://relate.devpost.com/`、`https://relate.devpost.com/rules`
2. **Relate 官方文件（Python 快速入門與 API 參考）**：`https://relatedb.ai/docs/get-started/python/`、`https://relatedb.ai/docs/reference/api/python/`
3. **Relate 官方文件首頁**：`https://relatedb.ai/docs/`

### 5.2 官方時程與必備交付物差距
- **官方截止時間**：`2026-12-11 18:00 PST`（即 `2026-12-12 10:00 Asia/Taipei`）；評審期 `2026-12-12` 至 `2026-12-16`；得獎公布 `2026-12-17`。
- **必備交付物檢查表**：
  1. **公開 GitHub Repository 且必須加上 topic `relate`**：**未驗證**（目前僅檢視本地 worktree，尚未確認遠端 GitHub 可見性與 topic 標籤）。
  2. **清晰的 `README.md` 與 AI/API 揭露**：**草稿階段**（目前 [`README.md`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/README.md) 仍標註「未執行驗證」與「draft」AI 揭露）。
  3. **實際運行 Relate 的程式碼**：**未驗證**（環境尚無 `relate-db`）。
  4. **可供評審檢視的持久化 Relate store（`.rl` 或目錄）**：**缺失**（`data/decisions.rl` 尚未產生與檢查）。
  5. **1–2 分鐘 Demo 影片（無須登入或付費即可觀看）**：**缺失**。

### 5.3 官方評分構面（共 100 分）差距評估
| 評分構面（權重） | 官方評估重點 | 目前作品現況與主要差距 |
| :--- | :--- | :--- |
| **Relate and connected context (30%)** | 是否充分發揮 Relate 圖譜關係與上下文連結能力（特別是 AI/Agent 情境）。 | 目前僅 9 個靜態節點與 1 條基礎可變長度路徑查詢，缺乏動態新增資料與更豐富的上下文連結（如稽核事件、替代證據計數）。 |
| **Functionality and completeness (25%)** | 程式穩定度、可實際運作性與功能完整度。 | 尚未於實機跑通 Relate；缺乏資料建立指令與圖形化介面（UI）。 |
| **Usefulness (20%)** | 實用價值與解決真實問題的能力。 | 問題切入點明確務實，但缺少資料匯入與複審閉環，尚無法直接應用於真實專案。 |
| **Documentation and reproducibility (15%)** | README 清晰度、環境重現性與透明度。 | **優勢**：文件極為誠實透明，明確區分預期與已驗證結果。<br>**差距**：`requirements.txt` 未鎖版、尚未填入實測結果。 |
| **Creativity (10%)** | 構想原創性與實作巧思。 | 概念源自經典 Truth Maintenance / Provenance，不應誇大原創性；應明確定位為「極簡、零伺服器、單檔 `.rl` 可攜式決策爆炸半徑檢視器」。 |

---

## 6. 相關工具比較（含出處，避免無根據宣稱新穎性）

依據 [`HANDOFF.md`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/HANDOFF.md) 要求，以下對比既有理論與工具，作為產品定位與避免不實宣稱的依據：

| 理論 / 工具 | 定位與核心機制 | 參考來源 | 與 DecisionTrace 的差異與啟示 |
| :--- | :--- | :--- | :--- |
| **TMS / ATMS** | Jon Doyle (1979) 提出 Truth Maintenance System；Johan de Kleer (1986) 擴展為 Assumption-based TMS，以相依網路自動傳播假設變更與信念修正。 | Doyle, *A Truth Maintenance System* (1979); de Kleer, *An Assumption-based TMS* (1986) | DecisionTrace 取其「依賴圖影響傳播」的輕量人工複審子集，刻意不做全自動非單調邏輯推論。 |
| **W3C PROV-O** | W3C 標準化資料溯源本體（Entity / Activity / Agent），常以 RDF/OWL 與 SPARQL 實作。 | `https://www.w3.org/TR/prov-o/` | PROV-O 嚴謹但門檻高；DecisionTrace 簡化為 3 標籤 Cypher 單檔模型，降低開發團隊導入成本。 |
| **ADR / MADR** | 以 Markdown 儲存於 Git 的架構決策紀錄，詳述脈絡、選項優缺點與結果。 | `https://adr.github.io/madr/` | MADR 長於文字脈絡，但缺乏多跳相依圖譜的自動化爆炸半徑查詢，兩者具高度互補性。 |
| **Graphiti (by Zep)** | 專為 AI Agent 設計的雙時間（bi-temporal）知識圖譜，支援事實在時間軸上的失效與演化（通常需圖資料庫伺服器與 LLM）。 | `https://github.com/getzep/graphiti` | DecisionTrace 採零伺服器、零執行期 LLM、單檔 `.rl` 設計；但目前缺少 Graphiti 的時間軸/歷史失效保留能力。 |
| **Kuzu** | 嵌入式（in-process）高效能 Cypher 屬性圖資料庫，常被稱為圖資料庫界的 DuckDB。 | `https://github.com/kuzudb/kuzu` | 證明「嵌入式 Cypher 圖資料庫」並非新發明；DecisionTrace 的競賽價值在於驗證並運用 Neo4j Relate 單檔 `.rl` 生態解決具體的決策審查問題。 |

---

## 7. 實際執行的命令與測試結果（100% 實測紀錄）

以下所有指令皆於審查工作目錄 `/Users/qishaowei/Desktop/DecisionTrace-Gemini` 實際執行，結果一字不改如實記錄：

| 序號 | 執行指令 | 結束碼 / 狀態 | 實際輸出摘要 |
| :--- | :--- | :--- | :--- |
| 1 | `pwd` | `0` | `/Users/qishaowei/Desktop/DecisionTrace-Gemini` |
| 2 | 沙箱內 `git status` | `128`（沙箱權限隔離） | `fatal: not a git repository: (null)`（因 `.git` 為 worktree 檔案，指向沙箱外的 `/Users/qishaowei/Desktop/DecisionTrace/.git/worktrees/DecisionTrace-Gemini`） |
| 3 | 授權讀取 Git 狀態：`git status -sb && git branch -vv && git log -n 10 --format="%H %ci %d %s"` | `0` | 分支 `gemini/review`，working tree clean；`e1858bd4c373589e1b8e215379694e190a590292 2026-12-11 20:32:45 +0800 (HEAD -> gemini/review, origin/main, main, claude/core) Initial DecisionTrace prototype` |
| 4 | `python3 --version` 與跨直譯器檢查（`/opt/homebrew/bin/python3.10`、`3.12`、`3.14`、`/usr/bin/python3`） | `0`（匯入皆失敗） | 預設 `Python 3.14.0`（`/Library/Frameworks/Python.framework/Versions/3.14/bin/python3`）；所有已安裝直譯器（`3.9.6`、`3.10.22`、`3.12.14`、`3.14.0`、`3.14.6`）匯入 `relate` 皆回傳 `ModuleNotFoundError: No module named 'relate'` |
| 5 | `python3 -m py_compile app.py test_app.py` | `0`（PASS） | `py_compile OK` |
| 6 | `python3 -m unittest -v` | `1`（**FAIL / ERROR**） | `ImportError: Failed to import test module: test_app` / `ModuleNotFoundError: No module named 'relate'`（`Ran 1 test in 0.000s`, `FAILED (errors=1)`） |
| 7 | `python3 -B app.py --help` | `0`（PASS） | 正常顯示 `usage: app.py [-h] [--db DB] {init,report,withdraw,restore} ...` |
| 8 | `python3 -B -c "import app; ..."`（驗證 `DEFAULT_DB` 與無效狀態防呆） | `0`（PASS） | `DEFAULT_DB: /Users/qishaowei/Desktop/DecisionTrace-Gemini/data/decisions.rl`<br>`DEFAULT_DB exists: False`<br>`set_status invalid check OK: Unknown evidence status` |

---

## 8. 可重現測試案例設計（待批准安裝 `relate-db` 後執行）

以下設計 12 項可重現測試案例。**目前所有涉及 `relate` 執行之測試狀態皆為 `待執行（BLOCKED：尚未獲准安裝 relate-db）`**。

| 編號 | 測試名稱 | 輸入 / 操作步驟 | 預期結果 | 對應風險 | 目前狀態 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **TC-01** | 乾淨安裝與版本鎖定 | 建立 `.venv`，執行 `pip install relate-db` 並印出 `relate.__version__` | 安裝成功，無需編譯失敗，取得明確版本號 | F-01, F-07 | 待執行 |
| **TC-02** | 原有整合測試 `test_app.py` | 執行 `python -m unittest -v` | `seed` 冪等、撤回 `E2` 重開後仍影響 `D1`/`D2`、`D3` 無旗標、`missing` 拋 `ValueError`、還原 `E2` 後 `impact_paths == []` | F-01, F-02 | **FAIL**（缺套件） |
| **TC-03** | 還原持久化與 Companion Files 檢查 | `withdraw E2` → 關閉 → `restore E2` → 關閉 → 重開執行 `report`，並檢查目錄檔案清單 | 重開後狀態確實為 `valid`；確認是否僅有單一 `.rl` 檔或存在必要 companion files | F-01, F-08 | 待執行 |
| **TC-04** | CLI 端對端流程 | 依序執行 `app.py --db tmp.rl init`、`withdraw E2`、`report`、`restore E2` | 每次皆回傳 exit 0 與合法 JSON，輸出與預期一致 | F-01, F-08 | 待執行 |
| **TC-05** | 空資料庫執行 `report` 副作用測試 | 對不存在的 `--db empty.rl` 直接執行 `app.py --db empty.rl report` | **預期揭露 F-03 缺陷**：現況會自動建立並 seed 9 筆資料；修正後應不自動寫入 | F-03 | 待執行 |
| **TC-06** | 雙重影響與鑽石依賴（Diamond DAG） | 建構 `D2->D1`、`D2->C2`、`D3->D1`、`D3->D2` 並撤回 `E2` | `D2` 應能明確判別同時具 `direct` 與 `downstream` 關聯；`D3` 不重複出現於 `decisions` 清單 | F-04 | 待執行 |
| **TC-07** | 8-hop 邊界與 9-hop 超界 | 建構長度為 9 跳的 `D9->...->D1->C1<-E1` 鏈並撤回 `E1` | `D1..D8` 被標記；**現況預期揭露 F-04**：`D9` 被靜默漏報；修正後應輸出 `depth_limit_reached: true` | F-04 | 待執行 |
| **TC-08** | 循環相依與自環 | 建構 `D1->D2->D1` 與 `D1->D1` 並撤回支撐 `D1` 的證據 | 查詢正常終止不陷入無窮迴圈，且無重複決策列 | F-04, F-08 | 待執行 |
| **TC-09** | 多重證據支撐同一 Claim | `E1` (`valid`) 與 `E2` (`withdrawn`) 皆 `SUPPORTS` `C1` | 維持保守旗標（`D1` 仍被標記），修正後應揭露 `C1` 尚餘 1 筆有效證據 | F-05 | 待執行 |
| **TC-10** | 多筆證據撤回與部分還原 | 同時撤回 `E1`、`E2`（皆影響 `D1`），僅還原 `E1` | `D1` 與 `D2` 仍必須維持 `REVIEW REQUIRED` | F-05, F-08 | 待執行 |
| **TC-11** | 重複 ID 與無效狀態防呆 | 資料庫插入兩筆 `id='E1'` 後呼叫 `set_status`；傳入 `status='invalid'` | 兩者皆應拋出 `ValueError`，不靜默覆寫 | F-09, F-10 | 部分驗證（僅無效狀態於無 DB 下通過） |
| **TC-12** | Cypher Injection 防護 | 傳入 `evidence_id = "E2'}) MATCH (n) DETACH DELETE n //"` | 拋出 `ValueError`（找不到單一證據），圖譜節點數維持不變 | F-10 | 待執行 |

---

## 9. 最小高價值改善方案（距離截止約 13 小時，依優先序分級）

以下建議完全維持現有核心產品方向，供 Claude Code 實作與專案經理排程參考：

### P0 — 提交前必做（阻斷級修正）
1. **建立環境並實機跑通 Relate**：於獨立 `.venv` 安裝 `relate-db`，驗證 `app.py` 與 `test_app.py`，修復任何實際 API/Cypher 相容問題（特別檢查 `rows()` 的 `params=None` 傳參），並於 `requirements.txt` 鎖定精確版本。
2. **消除 `report` 的寫入副作用**：僅在 `init` 指令執行 `seed(conn)`；`report`、`withdraw`、`restore` 面對未初始化資料庫應回報明確提示。
3. **強化 `IMPACT` 查詢與報告輸出**：
   - 將 `WHERE e.status = 'withdrawn'` 前移至第一個 `MATCH`。
   - 為受影響決策標註 `impact_type`（`direct` / `downstream` / `direct+downstream`）與 `min_hops`。
   - 偵測第 9 跳是否存在，於報告中輸出 `depth_limit_reached: bool`。
   - 於 `EDGES` 加上 `ORDER BY source, relation, target`；於 `CLAIMS` 揭露剩餘有效證據數。
4. **產生並檢查持久化範例資料庫**：執行 CLI 流程後乾淨關閉連線，檢查 `data/decisions.rl`（及任何 Relate 必要的 companion files）無敏感資訊後提交。
5. **補齊測試與更新 `README.md`**：實作 `TC-03`–`TC-12`，將實測結果與 AI 貢獻揭露寫入 `README.md`，並確認 GitHub repo 公開與 `relate` topic。

### P1 — 高性價比加分項（時間允許強烈建議，直接提升 Connected Context 30% 與 Functionality 25%）
1. **最小動態寫入能力**：提供 CLI 指令（如 `add-evidence` / `add-claim` / `add-decision` / `link` 或從 JSON 匯入），擺脫「僅能操作寫死 9 筆節點」的限制。
2. **輕量本地視覺化 Web UI**：使用 Python 內建 `http.server` 搭配單檔 HTML/SVG（或 Mermaid），直接讀取 `decisions.rl` 節點與邊，支援互動式撤回/還原並高亮顯示 `direct` 與 `downstream` 爆炸半徑，能大幅提升 Demo 影片說服力。
3. **撤回/還原稽核紀錄**：在節點或獨立 `AuditEvent` 紀錄時間戳記與理由，讓「DecisionTrace」具備真正的可追溯歷史。

### P2 — 賽後延伸
- 提供 MCP Tool 或 AI Agent Hook，讓開發中的 Agent 在決策前自動查詢/寫入 `.rl` 圖譜；支援決策複審簽核狀態（`reviewed` / `superseded`）。

---

## 10. 90 秒 Demo 分鏡腳本草案

> **注意**：所有畫面與數據必須來自實際執行的程式與真實輸出的 `.rl` 資料庫，嚴禁使用假資料或模擬畫面。

- **0:00–0:15｜問題痛點**：簡短說明 AI 輔助開發中常見問題——某個測試假設失效時，團隊往往不知道下游有多少決策已經受影響。
- **0:15–0:30｜為什麼選擇 Relate**：展示 DecisionTrace 的單檔嵌入式圖譜 `data/decisions.rl`（無須啟動資料庫伺服器、無須登入或外部 API Key），說明 `Evidence -> Claim <- Decision <- Decision` 模型。
- **0:30–0:55｜核心實機操作（爆炸半徑）**：執行 `python app.py withdraw E2`（或在輕量 UI 點擊撤回 `E2`），即時顯示 `D1` 被標為 `direct`、`D2` 被標為 `downstream`，而無關的 `D3` 保持未標記。
- **0:55–1:15｜持久化與還原驗證**：結束程式後重新開啟 `data/decisions.rl` 執行 `report`，證明撤回狀態已持久保存；接著執行 `restore E2` 清除旗標。
- **1:15–1:30｜工程品質與結語**：帶過 `python -m unittest -v` 全數通過畫面、單檔 `.rl` 檔案位置與公開 GitHub repo（含 `relate` topic），總結「輕量、可檢視、可重現的決策影響追蹤」。

---

## 11. G-001 交付報告強制欄位總覽

- **任務編號、工作分支及審查基準版本**：`G-001` ｜ 分支 `gemini/review` ｜ 基準提交 `e1858bd4c373589e1b8e215379694e190a590292`
- **已完成事項**：
  1. 確認工作目錄、Git worktree 分支與基準版本。
  2. 完整閱讀並審查 `HANDOFF.md`、`README.md`、`app.py`、`test_app.py`、`requirements.txt`、`gitignore`。
  3. 完成產品目標、圖譜 Schema、系統架構與資料流分析。
  4. 查證 Relate 官方文件與 Devpost 競賽規則，完成整合相容性與競賽差距分析，並完成既有工具比較。
  5. 執行無依賴靜態檢查（`py_compile`、`--help`、邊界函式檢查）與測試執行嘗試（紀錄實際報錯）。
  6. 設計 12 項可重現測試案例（`TC-01`–`TC-12`）、分級改善方案（P0/P1/P2）及 90 秒 Demo 分鏡草案，並產出本報告 `REVIEW.md`。
- **進行中事項**：無（第一階段獨立審查文件已寫入 `REVIEW.md`，等待環境批准與 Claude Code 實作推進）。
- **待驗證事項**：
  - `pip install relate-db` 於本機之可用性與版本鎖定。
  - `app.py` 與 `test_app.py` 針對真實 `relate` 套件之執行結果（特別是 `rows(conn, query, None)`、`dict(row)`、`.single()`、`*0..8` 查詢與單檔 `.rl` checkpoint 持久化）。
  - `TC-01` 至 `TC-12` 實機測試結果。
  - 遠端 GitHub repository 公開狀態與 `relate` topic 設定。
- **未知事項**：
  - `relate-db` 實際安裝後於 macOS / Python 3.14 的 exact version 與是否存在任何 Cypher 25 語法差異。
  - 單檔 `.rl` 在關閉連線後是否會產生必須一併追蹤提交的 companion files（`.wal` / `.lock` 等）。
  - Claude Code 目前在 `claude/core` 分支的開發進度（截至本報告撰寫時，`claude/core` 仍停留在基準提交 `e1858bd`，尚未有新提交）。
- **實際執行的命令與測試結果**：詳見第 7 節（`py_compile` 通過；`app.py --help` 與 `set_status` 無效狀態檢查通過；`python3 -m unittest -v` 因缺少 `relate` 套件失敗）。
- **發現的問題、證據及嚴重程度**：詳見第 4 節（共 10 項：`Critical` 1 項、`High` 4 項、`Medium` 3 項、`Low` 2 項）。
- **建議修正方案**：詳見第 9 節（P0 必做 5 項、P1 高性價比 3 項、P2 延伸）。
- **剩餘阻礙（需 Human / PM 批准與決策）**：
  1. **批准安裝依賴**：需明確批准於本地虛擬環境（`.venv`）安裝 `relate-db`，方能解除 `F-01` 並執行 `TC-01`–`TC-12` 實測。
  2. **P1 範疇拍板**：請 PM（ChatGPT / Starward）與 Human 確認在剩餘約 13 小時內，是否將「輕量本地 Web UI」與「CLI 新增節點/邊指令」納入 Claude Code 的 P1 實作範疇。
  3. **外部交付物確認**：確認公開 GitHub repo 已加上 `relate` topic，並安排 1–2 分鐘 Demo 影片錄製。
