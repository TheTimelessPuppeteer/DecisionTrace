# 自訂 JSON 匯入初步實測紀錄（基準 `dda0744` — 歷史紀錄）

> **重要聲明**：本紀錄係針對 PR #3 初步提交 `dda0744a6dc467e79d2fa3677fb42ff17dd1cb80`（於隔離暫存副本 `<isolated-temp-dir>`）所執行之**歷史初步實測**。後續修正版本（`fbb569e`）與最終整合驗收（`e045917` + `gemini/import-qa`）之完整測試結果與合併結論，請參閱最終驗收報告：[`IMPORT_ACCEPTANCE_REPORT.md`](../../IMPORT_ACCEPTANCE_REPORT.md)。

---

## 1. 實測環境與執行統計

- **測試標的**：PR #3 Commit `dda0744a6dc467e79d2fa3677fb42ff17dd1cb80`
- **測試套件**：[`tests/independent/test_import_acceptance.py`](../../tests/independent/test_import_acceptance.py) + [`tests/independent/test_baseline_tc01_tc12.py`](../../tests/independent/test_baseline_tc01_tc12.py)
- **資料庫引擎**：真實 `relate-db==1.6.0`（隔離 `./.venv`，Python `3.14.0`，Node.js `v22.23.1`）
- **展示資料庫完整性**：`data/decisions.rl` 經全程檢查未遭修改（SHA-256：`6ba70566963a8a42cf11abe682e74439489cf5653153a67e1e0246a3a45f6355`）

| 測試群組 | 數量 | PASS | FAIL / ERROR | 說明 |
| :--- | :---: | :---: | :---: | :--- |
| **North Star 資料集與情境 (`IQ-01`–`IQ-02`)** | 2 | **2** | 0 / 0 | 15 節點 / 15 邊匯入、`S-1` / `S-2` / `S-3` 模擬撤回、還原與跨程序持久化全數通過 |
| **格式、重複 ID、關係、覆寫、原子性與防注入 (`IQ-03`–`IQ-15`)** | 13 | **13** | 0 / 0 | 所有拒絕規則、原子清理、Cypher Injection 與 XSS 轉義皆通過 |
| **匯入後 Live Web UI (`IQ-16`)** | 1 | **1** | 0 / 0 | 15 `<rect>`、15 條邊、零標題截斷、重啟持久化、`Host`/`Origin` `403` 防護通過 |
| **基準回歸 (`TC-01`–`TC-12`)** | 12 | **12** | 0 / 0 | 原有功能無退化 |
| **額外邊界驗收 (`EDGE-01`–`EDGE-05`)** | 5 | **1** | 3 / 1 | 精確重現 `dda0744` 待修正邊界（詳見第 2 節） |

---

## 2. `EDGE-01`–`EDGE-05` 初步發現摘要（供 C-003/修正版對照）

1. **`EDGE-01` [FAIL — `__proto__` JS 原型污染/遺失]**：`dda0744` 允許匯入 `id: "__proto__"`，但 `ui.py` 前端 JS 使用 `{}` 物件索引 `nodes[n.id]`，導致 `__proto__` 節點自 `Object.values(nodes)` 消失（僅渲染 `2` 個 `<rect>` 而非 `3` 個）。
2. **`EDGE-02` [PASS — URL dot-segment 直接 HTTP 層]**：`http.client` 直接傳送 `/api/withdraw/.` 與 `/api/withdraw/..` 回 `200`（註：瀏覽器會先依 RFC 3986 正規化 dot-segment，最終驗收時仍需確認是否已於匯入或編碼層防呆）。
3. **`EDGE-03` [FAIL — Unicode C1 控制字元]**：合法中文與 Emoji（`證據-1` / `測試通過 ✅`）正常通過，但 C1 控制字元 `\x85` 未被拒絕（僅過濾 `< 32` 與 `127`）。
4. **`EDGE-04` [FAIL — 檔案系統錯誤]**：傳入目錄作為 `json_file` 時，未捕捉 `IsADirectoryError`，於 stderr 印出 raw Python Traceback。
5. **`EDGE-05` [ERROR — 發布後 `report()` 失敗]**：`app.main()` 未針對 `import-json` 發布後 `report()` 失敗提供清楚的「已發布成功但讀取報告失敗」非 Traceback 訊息。

---

## 3. 重現指令

```sh
DECISIONTRACE_TARGET_DIR=<isolated-temp-dir> .venv/bin/python -B -m unittest tests.independent.test_import_acceptance -v
```
