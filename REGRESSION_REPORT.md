# DecisionTrace 獨立回歸驗收報告（G-003）

## 1. 驗收基本資訊

| 欄位 | 內容 |
| :--- | :--- |
| **任務編號** | `G-003`（獨立回歸驗收） |
| **驗收對象** | PR #1（`https://github.com/TheTimelessPuppeteer/DecisionTrace/pull/1`） |
| **驗收 Commit SHA** | `8ad4560e18e9b4d6d93688f1df6771d25ff25b43`（`C-001 round 2: address Antigravity review findings`） |
| **隔離測試副本方式** | 透過 `mktemp -d` + `git archive 8ad4560... \| tar -x` 匯出至獨立暫存目錄 `<isolated-temp-dir>`，**未修改 Claude 工作目錄**，亦保留原始 `REVIEW.md` 與 `INDEPENDENT_TESTS.md` 不變 |
| **執行環境** | macOS arm64、Python `3.14.0`（`.venv`）、`relate-db==1.6.0`、Node.js `v22.23.1` |
| **驗收時間** | 2026-12-11（Asia/Taipei） |

---

## 2. 驗收總結論與明確合併建議

### 結論：**有條件核准合併（Conditional Approval — 建議先修正 2 項 Web UI 缺陷後合併，或合併後立即以 hotfix 補齊）**

1. **核心後端 / Relate / CLI / 圖遍歷邏輯：已達合併標準（READY）**
   - Claude 全部 **9/9** 測試於 `relate-db==1.6.0` 全數通過（`0.750s`）。
   - 獨立基準回歸 **TC-01 至 TC-12** 依 G-003 核准規格 **12/12 全數通過**（原本 G-002 失敗的 `TC-05`、`TC-06`、`TC-07` 已全部修復並轉為 PASS）。
   - 提交的展示資料庫 `data/decisions.rl` 經唯讀驗證完整無損（SHA-256：`6ba70566963a8a42cf11abe682e74439489cf5653153a67e1e0246a3a45f6355`）。

2. **Web UI 新發現缺陷（阻斷評估與分級）**
   - **UI-01 [High — 建議合併前修正]**：當圖譜節點缺少 `title`（Relate 回傳 `null`）時，`ui.py:158` 執行 `n.title.length` 會拋出未捕獲的 `TypeError: Cannot read properties of null (reading 'length')`，導致整個 Web UI 渲染崩潰空白（連 Claude 自己的 `TraversalTest` 圖譜資料都會觸發）。
   - **UI-02 [Medium — 建議合併前修正]**：當圖譜為空（0 節點）時，`ui.py:132` `Math.max(...[]) + 60` 產生非法 SVG 屬性 `viewBox="0 0 960 -Infinity"`。
   - **UI-03 [Medium — Security]**：`ui.py:203` 僅檢查 `origin != f'http://{self.headers.get("Host")}'`，未驗證 `Host` 必須為 `127.0.0.1` 或 `localhost`。實測送出偽造 `Host: evil.example:<port>` 與 `Origin: http://evil.example:<port>` 的 `POST /api/withdraw/E2` 會回傳 `200` 並修改資料庫（DNS Rebinding 風險）。
   - **UI-04 [Low]**：`ui.py:60, 70` 未對路徑參數執行 `urllib.parse.unquote()`，前端 `encodeURIComponent()` 編碼後之含空白 ID（`E%2099`）會回傳 `400`。

3. **非阻斷殘留項（依 G-003 核准規格不阻斷合併，但如實記錄）**
   - `decisions` 仍未提供 `min_hops` 欄位；`claims` 仍未揭露 `TC-09` 的剩餘有效證據數（`remaining_valid_evidence`）。
   - `app.py:27` `IMPACT` 中 `WHERE e.status = 'withdrawn'` 仍位於第二個 `MATCH` 之後；`EDGES` 排序仍為 `ORDER BY source, target`（未含 `relation`）。
   - `README.md:47` AI 揭露仍寫 `"Gemini/Antigravity review has not occurred yet."`，**提交 Devpost 競賽前務必更新**。

---

## 3. Claude 全部 9 項測試重跑結果（`target_8ad4560`）

執行指令：
```sh
cd <isolated-temp-dir> && <repo-root>/.venv/bin/python -B -m unittest -v
```
實測結果（**9/9 PASS**，`Ran 9 tests in 0.750s`）：
- `test_cli_persists_across_processes` ... `ok`
- `test_execute_accepts_none_params` ... `ok`
- `test_persistence_and_impact` ... `ok`
- `test_report_is_read_only` ... `ok`
- `test_diamond_and_cycle_have_no_duplicate_rows` ... `ok`
- `test_eight_hop_boundary` ... `ok`
- `test_multiple_withdrawn_evidence_paths` ... `ok`
- `test_unrelated_decision_not_flagged` ... `ok`
- `test_withdraw_restore_round_trip` ... `ok`

---

## 4. 修正前後測試比較表（`e1858bd` G-002 vs `8ad4560` G-003）

| 編號 | 測試項目 | G-002 (`e1858bd`) | G-003 (`8ad4560`) | 變更說明與實測證據 |
| :--- | :--- | :---: | :---: | :--- |
| **TC-01** | `relate-db==1.6.0` 與版本鎖定 | PASS | **PASS** | `requirements.txt` 已鎖定為 `relate-db==1.6.0` |
| **TC-02** | 原有整合測試 `test_app.py` | PASS | **PASS** | 持久化、撤回、還原、錯誤處理皆通過 |
| **TC-03** | 還原持久化與單檔 `.rl` 檢查 | PASS | **PASS** | 關閉後僅見單檔 `.rl`，無殘留 `.wal`/`.lock` |
| **TC-04** | CLI 端對端流程 | PASS | **PASS** | `init` / `withdraw` / `report` / `restore` 皆正常 |
| **TC-05** | 空資料庫執行 `report` 唯讀性 | **FAIL** | **PASS** | 缺檔時拒絕執行且不建檔；既有檔執行 `report` 前後 SHA-256 完全一致 |
| **TC-06** | 雙重影響與鑽石依賴（核准規格） | **FAIL** | **PASS** | 依 G-003 核准規格：`D1`=`direct`、`D2`=`direct`（**direct 優先**）、`D3`=`downstream`，無重複列；註：`min_hops` 仍缺（非阻斷） |
| **TC-07** | 8-hop 邊界與截斷可見性 | **FAIL** | **PASS** | `D0..D8` 正確標記、`D9..D10` 為 `none`、`max_hops == 8`、`beyond_hop_limit == ['D9']` |
| **TC-08** | 循環相依（`D1<->D2`）與自環 | PASS | **PASS** | 正常終止並正確標記 `D1` (`direct`)、`D2` (`downstream`) |
| **TC-09** | 多重證據保守旗標（核准規格） | **FAIL** | **PASS** | 保守旗標正確標記 `D1` 為 `REVIEW REQUIRED (DIRECT)`；註：`claims` 仍缺剩餘有效證據數（依 G-003 規則 5 列為非阻斷缺口） |
| **TC-10** | 多筆撤回與部分還原 | PASS | **PASS** | 僅還原 `E1` 時，`D1`/`D2` 仍由 `E2` 維持標記 |
| **TC-11** | 重複 ID 與無效狀態防呆 | PASS | **PASS** | 皆正確拋出 `ValueError` |
| **TC-12** | Cypher Injection 防護 | PASS | **PASS** | 注入 payload 拋 `ValueError`，節點數維持 9 |

---

## 5. Web UI 與回歸驗收矩陣（共 9 項新增測試：5 PASS / 3 FAIL / 1 ERROR）

| 測試項目 | 執行環境 | 結果 | 實測輸出與證據 |
| :--- | :--- | :---: | :--- |
| `test_committed_demo_db_readonly_integrity` | Relate 1.6.0 (`read_only=True`) | **PASS** | `data/decisions.rl`（36,864 bytes）含 `E1..E3`（皆 `valid`）、`C1..C3`、`D1..D3`、7 條邊、`impact_paths == []`；前後 SHA-256 皆為 `6ba70566...355` |
| `test_ui_live_http_render_withdraw_restore_persist` | 真實 `HTTPServer(127.0.0.1)` | **PASS** | `GET /` (200 HTML)、`GET /api/report` (200)、`POST /api/withdraw/E2` (200, `D1`=`direct`, `D2`=`downstream`)、**重啟 Server 後仍維持撤回狀態**、`POST /api/restore/E2` (200) |
| `test_ui_security_cross_origin_rejected` | 真實 `HTTPServer(127.0.0.1)` | **PASS** | `Origin: http://evil.example` 與 `Origin: null` 皆回 `403`（`cross-origin request refused`），DB SHA-256 未變 |
| `test_ui_security_spoofed_host_dns_rebinding_check` | 真實 `HTTPServer(127.0.0.1)` | **FAIL** | **實證 UI-03**：`Host: evil.example:<port>` + `Origin: http://evil.example:<port>` 回傳 `200`（預期 `403`）並修改資料庫 |
| `test_ui_url_encoded_evidence_id_round_trip` | 真實 `HTTPServer(127.0.0.1)` | **FAIL** | **實證 UI-04**：`POST /api/withdraw/E%2099` 回傳 `400`（未執行 `unquote()`） |
| `test_ui_js_render_normal_withdrawn_and_beyond_warning` | Node.js `v22.23.1` 執行 `ui.py` `<script>` | **PASS** | `viewBox="0 0 960 290"`、9 個 `<rect>`、7 條 `marker-end="url(#arr)"` 邊、`t-direct`/`t-downstream` 與 `#beyond` 警告皆正確輸出 |
| `test_ui_js_render_xss_escaping` | Node.js `v22.23.1` | **PASS** | `<img src=x onerror=alert(1)>` 成功轉義為 `&lt;img ...`，無原生 `<img` 標籤 |
| `test_ui_js_render_empty_graph_edge_case` | Node.js `v22.23.1` | **FAIL** | **實證 UI-02**：空圖譜產生非法 `viewBox="0 0 960 -Infinity"` |
| `test_ui_js_render_missing_title_edge_case` | Node.js `v22.23.1` | **ERROR** | **實證 UI-01**：無 `title`（`null`）時於 `ui.py:158` 拋出 `TypeError: Cannot read properties of null (reading 'length')` |

---

## 6. 獨立可重現測試套件（`tests/independent/`）

已將所有基準與回歸測試納入 [`tests/independent/`](tests/independent/README.md)：
- [`tests/independent/__init__.py`](tests/independent/__init__.py)
- [`tests/independent/test_baseline_tc01_tc12.py`](tests/independent/test_baseline_tc01_tc12.py)（`TC-01`–`TC-12`）
- [`tests/independent/test_regression_and_ui.py`](tests/independent/test_regression_and_ui.py)（Demo DB 稽核、Live HTTP、安全與 JS 渲染邊界測試）
- [`tests/independent/README.md`](tests/independent/README.md)

其他工程師重現指令（可透過 `DECISIONTRACE_TARGET_DIR` 指定任意目標檢出目錄）：
```sh
DECISIONTRACE_TARGET_DIR=/path/to/checkout .venv/bin/python -B -m unittest discover -s tests/independent -v
```

---

## 7. 針對新發現缺陷的最小修正建議（供 Claude 快速收尾）

1. **修正 `UI-01` 與 `UI-02`（`ui.py:132, 158`）**：
   - `const ys = Object.values(nodes).map(n => n.y); const h = (ys.length ? Math.max(...ys) : 200) + 60;`
   - `const t = String(n.title ?? '');` 後再檢查 `t.length > 28 ? t.slice(0, 27) + '…' : t`
2. **修正 `UI-03`（`ui.py:202-204`）**：
   - 驗證 `host = (self.headers.get('Host') or '').split(':')[0]` 必須屬於 `('127.0.0.1', 'localhost')`，否則回傳 `403`。
3. **修正 `UI-04`（`ui.py:60`）**：
   - 對 `parts[2]` 呼叫 `urllib.parse.unquote(parts[2])`。
4. **更新 `README.md` AI 揭露**：將 `"Gemini/Antigravity review has not occurred yet."` 更新為實際已完成的 G-001/G-002/G-003 審查與測試紀錄。
