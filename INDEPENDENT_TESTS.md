# DecisionTrace 獨立實測與驗證報告（G-002）

## 1. 測試任務基本資訊

| 欄位 | 內容 |
| :--- | :--- |
| **任務編號** | `G-002` |
| **審查角色** | Antigravity（獨立技術審查、測試與品質保證工程師 — North Star AI Team） |
| **工作目錄** | `/Users/qishaowei/Desktop/DecisionTrace-Gemini`（獨立 Git worktree） |
| **工作分支** | `gemini/review` |
| **審查基準版本（Commit SHA）** | `e1858bd4c373589e1b8e215379694e190a590292`（`Initial DecisionTrace prototype`） |
| **測試時間** | 2026-12-11（Asia/Taipei） |
| **隔離虛擬環境** | `/Users/qishaowei/Desktop/DecisionTrace-Gemini/.venv`（與全域 Python 及 Claude worktree 完全隔離） |
| **Python 版本** | `3.14.0`（`Clang 16.0.0`, macOS arm64） |
| **實裝 `relate-db` 精確版本** | `relate-db==1.6.0`（wheel：`relate_db-1.6.0-cp39-abi3-macosx_11_0_arm64.whl`；`import relate; relate.__version__ == '1.6.0'`） |
| **測試腳本位置** | 置於會話 scratch 目錄（不寫入 repo 核心檔案，避免與 `claude/core` 衝突）；所有測試資料庫皆建立於 `tempfile.TemporaryDirectory()` |
| **第二輪回歸基準說明** | 觀測到 `claude/core` 已有新提交 `35949c7`（`C-001`），依核准決策第 8 點保留至第二輪以相同 `relate-db==1.6.0` 進行獨立回歸測試；本報告僅針對基準版本 `e1858bd` 實測。 |

---

## 2. 測試結果總覽（TC-01 ~ TC-12）

- **總計 12 項獨立測試**：
  - **PASS（通過）**：`8` 項（`TC-01`、`TC-02`、`TC-03`、`TC-04`、`TC-08`、`TC-10`、`TC-11`、`TC-12`）
  - **FAIL（失敗 — 實證出 G-001 預警之品質/設計缺陷）**：`4` 項（`TC-05`、`TC-06`、`TC-07`、`TC-09`）
  - **BLOCKED（受阻）**：`0` 項
  - **NOT RUN（尚未執行）**：`0` 項

| 編號 | 測試項目 | 狀態 | 判定摘要 | 對應 `REVIEW.md` 項目 |
| :--- | :--- | :--- | :--- | :--- |
| **TC-01** | 隔離 `.venv` 安裝 `relate-db` 與版本確認 | **PASS** | 成功安裝 `relate-db==1.6.0`（arm64 `abi3` wheel），全域 Python 維持未安裝狀態 | F-01, F-07 |
| **TC-02** | 原有 `test_app.py` 整合測試 | **PASS** | `test_persistence_and_impact` 通過（`Ran 1 test in 0.031s`），證實核心 API 可於 `1.6.0` 執行 | F-01, F-02（已解除） |
| **TC-03** | 還原持久化與 Companion Files 檢查 | **PASS** | withdraw → close → reopen → restore → close → reopen 全數持久；僅產生單檔 `.rl`（`36864` → `45056` bytes），無殘留 `.wal`/`.lock` | F-01, F-08 |
| **TC-04** | CLI 端對端流程（`init` / `withdraw` / `report` / `restore`） | **PASS** | 4 步 CLI 皆 exit 0、輸出合法 JSON，結果與規格完全相符 | F-01, F-08 |
| **TC-05** | 空資料庫執行 `report` 不可有寫入副作用 | **FAIL** | 針對不存在的 `empty.rl` 執行 `report`，竟自動建立 `empty.rl`（36,864 bytes）並寫入 9 筆展示節點 | **F-03（實證確認）** |
| **TC-06** | 雙重影響與鑽石依賴（Diamond DAG） | **FAIL** | `decisions` 無重複列（PASS），但未輸出 `impact_type`（`direct`/`downstream`）或 `min_hops`，`impact_paths` 產生 5 筆重疊路徑 | **F-04（實證確認）** |
| **TC-07** | 8-hop 邊界與 9-hop 靜默截斷 | **FAIL** | `D0..D8` 正確標記，但 `D9` 被靜默標為 `NO WITHDRAWAL FLAG`，且報告無 `depth_limit_reached` / `truncated` 警告 | **F-04（實證確認）** |
| **TC-08** | 循環相依（`D1->D2->D1`）與自環（`D1->D1`） | **PASS** | 查詢於 `0.682 ms` 正常終止並標記 `D1`、`D2`，無無窮迴圈或重複決策列 | F-04, F-08 |
| **TC-09** | 多重證據支撐同一 Claim | **FAIL** | 保守旗標運作正常（`D1` 標為 `REVIEW REQUIRED`），但 `claims` 輸出未揭露剩餘有效證據數（僅含 `id`、`title`） | **F-05（實證確認）** |
| **TC-10** | 多筆證據撤回與部分還原 | **PASS** | 同時撤回 `E1`、`E2` 後僅還原 `E1`，`D1`/`D2` 仍維持 `REVIEW REQUIRED` 且 `impact_paths` 僅剩 `E2` | F-05, F-08 |
| **TC-11** | 重複 `Evidence.id` 與無效 `status` 防呆 | **PASS** | 無效狀態拋 `Unknown evidence status`；重複 `E1` 拋 `Expected one evidence item for E1; found 2` | F-09, F-10 |
| **TC-12** | Cypher Injection 防護與節點完整性 | **PASS** | 注入字串 `"E2'}) MATCH (n) DETACH DELETE n //"` 被參數化查詢阻擋並拋 `ValueError`，節點數維持 9 | F-10（正面驗證） |

---

## 3. 逐項實測紀錄（含實際指令與精確輸出）

### 3.1 API 相容性探測（解除 G-001 風險 `F-02`）
- **測試目的**：驗證 `relate-db 1.6.0` 對 [`app.py`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/app.py) 呼叫方式的實際支援度。
- **實測輸出**：
  - `conn.execute(query, None)`（位置參數傳 `None`）：**支援，未拋 `TypeError`**。
  - `row` 型別為 `relate.Record`，`dict(row)` 正常回傳 `{'id': 'E1'}`。
  - `.single()` 型別為 `relate.Record`，`single_res['n'] == 9`。
  - `with relate.connect(str(db)) as conn:` 退出後自動完成持久化，暫存目錄僅存在單檔 `probe.rl`（`36864` bytes）。

### 3.2 TC-01：隔離安裝與版本確認 — **PASS**
- **執行指令**：
  ```sh
  python3 -m venv /Users/qishaowei/Desktop/DecisionTrace-Gemini/.venv
  /Users/qishaowei/Desktop/DecisionTrace-Gemini/.venv/bin/python -m pip install -r /Users/qishaowei/Desktop/DecisionTrace-Gemini/requirements.txt
  /Users/qishaowei/Desktop/DecisionTrace-Gemini/.venv/bin/python -m pip show relate-db
  ```
- **關鍵輸出**：
  - `Successfully installed relate-db-1.6.0`（`relate_db-1.6.0-cp39-abi3-macosx_11_0_arm64.whl`）
  - 全域 `python3 -B -c "import relate"` 仍回傳 `ModuleNotFoundError: No module named 'relate'`（確認零全域污染）。

### 3.3 TC-02：原有 `test_app.py` 整合測試 — **PASS**
- **執行指令**：
  ```sh
  /Users/qishaowei/Desktop/DecisionTrace-Gemini/.venv/bin/python -B -m unittest -v
  ```
- **關鍵輸出**：
  ```text
  test_persistence_and_impact (test_app.IntegrationTest.test_persistence_and_impact) ... ok
  ----------------------------------------------------------------------
  Ran 1 test in 0.031s
  OK
  ```

### 3.4 TC-03：還原持久化與 Companion Files 檢查 — **PASS**
- **操作**：於暫存目錄建立 `tc03.rl` → `seed` → `withdraw E2` → 關閉 → 重開驗證 → `restore E2` → 關閉 → 第三次重開驗證。
- **關鍵輸出**：
  - 撤回關閉後目錄檔案：`[{'name': 'tc03.rl', 'bytes': 36864}]`；重開確認 `E2 == 'withdrawn'`，受影響為 `['D1', 'D2']`。
  - 還原關閉後目錄檔案：`[{'name': 'tc03.rl', 'bytes': 45056}]`；第三次重開確認 `E2 == 'valid'`、`flagged == []`、`impact_paths == []`。
  - 結論：關閉連線後 `.rl` 為單一獨立檔案，無殘留 `.wal` 或 `.lock` companion files。

### 3.5 TC-04：CLI 端對端流程 — **PASS**
- **操作**：透過 `subprocess.run` 依序執行 `--db <tmp>/cli.rl` 的 `init`、`withdraw E2`、`report`、`restore E2`。
- **關鍵輸出**：4 個指令全部 `returncode == 0`、`stderr == ""`、輸出合法 JSON；`withdraw E2` 與後續 `report` 皆精確標記 `D1`、`D2` 為 `REVIEW REQUIRED`，`D3` 為 `NO WITHDRAWAL FLAG`；`restore E2` 後 `impact_paths == []`；目錄僅存 `cli.rl`（`45056` bytes）。

### 3.6 TC-05：空資料庫執行 `report` 副作用測試 — **FAIL（實證 F-03）**
- **操作**：對不存在的 `<tmp>/empty.rl` 直接執行 `app.py --db <tmp>/empty.rl report`。
- **品質預期**：唯讀 `report` 指令不應擅自建立資料庫並寫入 9 筆展示資料。
- **實際結果**：`existed_before: false` → `exists_after_report: true`（`empty.rl`, `36864` bytes），`seeded_node_count_after_report: 9`、`returncode: 0`。
- **判定**：**FAIL**，證實 [`app.py:73-77`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/app.py#L73-L77) 讀取指令存在寫入副作用。

### 3.7 TC-06：雙重影響與鑽石依賴（Diamond DAG） — **FAIL（實證 F-04）**
- **操作**：建構 `E2->C2`、`D1->C2`、`D2->C2`、`D2->D1`、`D3->D1`、`D3->D2` 並執行 `report(conn)`。
- **實際結果**：
  - `decisions` 清單無重複 ID（`D1`、`D2`、`D3` 各一筆，皆為 `REVIEW REQUIRED`）。
  - `impact_paths` 輸出 5 筆路徑（`D2` 同時以 `direct: D1` 與 `direct: D2` 出現；`D3` 亦出現兩次），但 `decisions` 項目完全沒有 `impact_type`（區分 `direct` / `downstream` / `direct+downstream`）或 `min_hops` 欄位。
- **判定**：**FAIL**（`has_direct_vs_downstream_metadata: false`）。

### 3.8 TC-07：8-hop 邊界與 9-hop 靜默截斷 — **FAIL（實證 F-04）**
- **操作**：建構 `E1->C1<-D0<-D1<-...<-D9` 共 9 跳下游鏈並執行 `report(conn)`。
- **實際結果**：
  - `flagged_decisions`: `['D0', 'D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7', 'D8']`。
  - `D9`: `review == 'NO WITHDRAWAL FLAG'`。
  - `report_keys`: `['evidence', 'claims', 'decisions', 'impact_paths', 'edges']`（無任何 `depth_limit_reached` 或截斷警告欄位）。
- **判定**：**FAIL**（確認第 9 跳以後會被靜默漏報）。

### 3.9 TC-08：循環相依與自環 — **PASS**
- **操作**：建構 `D1->D2->D1` 與 `D1->D1` 並執行 `report(conn)`。
- **實際結果**：耗時 `0.682 ms` 正常終止；`flagged == ['D1', 'D2']`，`decisions` 長度為 `2` 無重複。

### 3.10 TC-09：多重證據支撐同一 Claim — **FAIL（實證 F-05）**
- **操作**：建構 `E1 (valid)->C1` 與 `E2 (withdrawn)->C1`，`D1->C1`。
- **實際結果**：
  - 保守旗標正常運作：`D1` 標為 `REVIEW REQUIRED`（子斷言 PASS）。
  - `claims` 輸出僅為 `[{'id': 'C1', 'title': 'Claim'}]`，未揭露剩餘有效證據數（子斷言 FAIL）。
- **判定**：**FAIL**（缺乏剩餘有效證據數揭露）。

### 3.11 TC-10：多筆證據撤回與部分還原 — **PASS**
- **操作**：於標準種子圖譜撤回 `E1` 與 `E2`，僅還原 `E1`。
- **實際結果**：`D1`、`D2` 維持 `REVIEW REQUIRED`，`D3` 維持 `NO WITHDRAWAL FLAG`，`impact_paths` 僅剩 `E2`。

### 3.12 TC-11：重複 `Evidence.id` 與無效 `status` 防呆 — **PASS**
- **實際結果**：
  - 無效狀態拋 `ValueError: Unknown evidence status`。
  - 插入重複 `E1` 後呼叫 `set_status` 拋 `ValueError: Expected one evidence item for E1; found 2`。

### 3.13 TC-12：Cypher Injection 防護與節點完整性 — **PASS**
- **實際結果**：傳入 `"E2'}) MATCH (n) DETACH DELETE n //"` 拋出 `ValueError: Expected one evidence item for E2'}) MATCH (n) DETACH DELETE n //; found 0`，圖譜總節點數維持 `9`。

---

## 4. 對照 G-001 未驗證假設之實測更新

| G-001 原列風險 | G-002 實測結論 |
| :--- | :--- |
| **F-01**（Relate 整合未驗證） | **部分解除**：核心程式碼已於 `relate-db 1.6.0` 成功執行；但基準分支 `e1858bd` 尚未產出可提交之 `data/decisions.rl` 與鎖版 `requirements.txt`。 |
| **F-02**（`params=None` / `dict(row)` / `.single()` API 風險） | **已解除**：實測 `relate-db 1.6.0` 完全支援 `conn.execute(q, None)`、`dict(Record)` 與 `.single()['n']`。 |
| **F-03**（`report` 讀取副作用） | **實證確認為真缺陷（TC-05 FAIL）**：空路徑執行 `report` 會寫入 9 筆展示資料。 |
| **F-04**（8-hop 靜默截斷與缺乏 `direct`/`downstream` 區分） | **實證確認為真缺陷（TC-06, TC-07 FAIL）**：`D9` 被靜默漏報，`decisions` 無影響層級與跳數標示。 |
| **F-05**（缺乏剩餘有效證據數揭露） | **實證確認為真缺陷（TC-09 FAIL）**：保守旗標正確，但未揭露 `valid_evidence_count`。 |
| **F-10**（參數化查詢防注入） | **實證確認有效（TC-12 PASS）**。 |

---

## 5. 環境隔離與非破壞性檢查證據

- `.venv` 僅建立於 `/Users/qishaowei/Desktop/DecisionTrace-Gemini/.venv`（已被 `.gitignore` 忽略）。
- 全域 Python（`/Library/Frameworks/Python.framework/Versions/3.14/bin/python3`）維持未安裝 `relate-db`。
- `data/decisions.rl` 與 `data/` 目錄於 repo 中維持不存在狀態（`No repo data/ dir OK`）。
- [`REVIEW.md`](file:///Users/qishaowei/Desktop/DecisionTrace-Gemini/REVIEW.md) 與所有核心檔案（`app.py`、`test_app.py`、`README.md`、`requirements.txt`、`HANDOFF.md`、`.gitignore`）均未修改。

---

## 6. 第二輪回歸測試計畫（針對 Claude `C-001`）

待 Claude Code 完成並經 PM 指示啟動第二輪測試時，將使用相同套件版本 `relate-db==1.6.0` 針對 `claude/core`（目前觀測到提交 `35949c7`）執行：
1. 重跑 `TC-01`–`TC-12` 驗證 `F-03`、`F-04`、`F-05`、`F-07` 是否已修復。
2. 獨立驗證 Claude 新增的單元/整合測試、鎖定版本後的 `requirements.txt`、持久化 `.rl` 檔案內容與 Web UI 端點/圖譜讀取功能。
