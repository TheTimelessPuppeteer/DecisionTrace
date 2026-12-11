# DecisionTrace 自訂 JSON 匯入獨立驗收規格（F-002）

## 1. 驗收範圍與原則

- **目標模組**：`claude/import` 分支即將實作之自訂 JSON 圖譜匯入功能（CLI 指令與核心匯入函式）。
- **測試環境標準**：維持隔離 `.venv`、Python `3.14.0`、`relate-db==1.6.0`、Node.js `v22.23.1`。
- **資料保護原則**：所有寫入與破壞性測試必須於 `tempfile.TemporaryDirectory()` 中執行，絕不修改已提交的 `data/decisions.rl`。

---

## 2. 獨立驗收測試矩陣（`IQ-01` – `IQ-16`）

### A. 正常匯入與持久化
| 編號 | 測試項目 | 輸入 / 操作 | 預期驗收標準（Blocking） |
| :--- | :--- | :--- | :--- |
| **IQ-01** | North Star 15 節點標準 JSON 匯入 | 對全新暫存 `.rl` 路徑執行匯入 North Star JSON（15 節點、15 邊） | Exit 0；`report()` 回傳 6 筆 `Evidence`、4 筆 `Claim`、5 筆 `Decision`、15 條邊、`impact_paths == []` |
| **IQ-02** | 匯入後跨程序持久化與模擬撤回 | 關閉程序後以新程序開啟同一 `.rl`，模擬撤回 `E5`（S-1）→ `report` → 還原 `E5` | `D1`=`direct`、`D2..D4`=`downstream`、`D5`=`none`；還原後 `impact_paths == []`；無殘留 `.wal`/`.lock` |

### B. 錯誤資料與格式驗證
| 編號 | 測試項目 | 輸入 / 操作 | 預期驗收標準（Blocking） |
| :--- | :--- | :--- | :--- |
| **IQ-03** | 非法 JSON 語法 / 結構缺漏 | 傳入截斷 JSON、非 UTF-8 檔案、缺少必要頂層鍵或型別錯誤（如 `edges` 為字串） | Exit 非 0（明確錯誤訊息，不印未處理 Traceback）；不建立殘缺 `.rl` 檔案 |
| **IQ-04** | 非法節點屬性與狀態 | `Evidence.status` 為 `'invalid'`、缺失 `id`、空白 `id`（`""` / `"   "`）、非法節點類型 | 拒絕匯入並回報明確欄位錯誤 |
| **IQ-05** | 缺失或 `null` 標題相容性 | 匯入 `title` 為 `null` 或省略 `title` 的節點（邊界相容測試） | 若 Schema 允許缺省標題，匯入成功且後續 `ui.py` 必須正常渲染 `(untitled ...)`；若 Schema 強制必填 `title`，則應明確拒絕 |

### C. 重複 ID 與跨標籤碰撞
| 編號 | 測試項目 | 輸入 / 操作 | 預期驗收標準（Blocking） |
| :--- | :--- | :--- | :--- |
| **IQ-06** | 同標籤重複 `id` | JSON 內含兩筆 `Evidence {id: "E1"}` | 必須在匯入前驗證階段拒絕，不得寫入重複節點 |
| **IQ-07** | 跨標籤重複 `id`（`VERIFICATION.md` #9） | JSON 內含 `Evidence {id: "X1"}` 與 `Claim {id: "X1"}` | 必須明確處理（建議在匯入驗證直接拒絕全域重複 `id`，或於 UI 改以 `(kind, id)` 作鍵）；不得靜默導致 UI 節點覆蓋消失 |

### D. 錯誤關係與結構邊界
| 編號 | 測試項目 | 輸入 / 操作 | 預期驗收標準（Blocking） |
| :--- | :--- | :--- | :--- |
| **IQ-08** | 懸空端點與未知關係 | 邊的 `source` 或 `target` 不存在；或 `relation` 為 `"CAUSES"` 等非白名單值 | 必須拒絕匯入並指出錯誤邊索引與原因 |
| **IQ-09** | 違反 Schema 端點標籤組合 | 如 `(Evidence)-[:DEPENDS_ON]->(Claim)`、`(Decision)-[:SUPPORTS]->(Evidence)`、`(Claim)-[:RELIES_ON]->(Decision)` | 必須拒絕匯入（僅允許 `E-SUPPORTS->C`、`D-RELIES_ON->C`、`D-DEPENDS_ON->D`） |
| **IQ-10** | 自環、重複邊與 >8 跳長鏈 | 匯入完全重複邊（若允許須無重複報告列）與 10 跳 `DEPENDS_ON` 長鏈並撤回根證據 | >8 跳長鏈須正常標記前 8 跳並於 `beyond_hop_limit` 揭露第 9 跳 |

### E. 資料庫覆寫保護
| 編號 | 測試項目 | 輸入 / 操作 | 預期驗收標準（Blocking） |
| :--- | :--- | :--- | :--- |
| **IQ-11** | 既有非空 `.rl` 預設防覆寫 | 目標 `.rl` 已存在並含既有資料時，執行預設匯入指令 | 必須拒絕覆寫並回傳非 0 exit code；原 `.rl` 檔案之 SHA-256 必須逐位元組完全不變 |
| **IQ-12** | 展示資料庫 `data/decisions.rl` 保護 | 執行整套匯入驗收測試套件前後比對 `data/decisions.rl` | `data/decisions.rl` SHA-256（`6ba70566963a8a42cf11abe682e74439489cf5653153a67e1e0246a3a45f6355`）前後完全一致 |

### F. 部分匯入失敗與原子性
| 編號 | 測試項目 | 輸入 / 操作 | 預期驗收標準（Blocking） |
| :--- | :--- | :--- | :--- |
| **IQ-13** | 節點合法但後段邊非法（部分失敗原子性） | JSON 前 5 個節點完全合法，但第 6 個節點或最後 1 條邊非法 | 整批匯入必須原子性失敗（all-or-nothing）：不得寫入任何節點，目標目錄不得留下半套資料的 `.rl` 檔案 |

### G. 安全與注入防護
| 編號 | 測試項目 | 輸入 / 操作 | 預期驗收標準（Blocking） |
| :--- | :--- | :--- | :--- |
| **IQ-14** | Cypher Injection 防護 | 於節點 `id`、`title` 或 `relation` 填入 `"X'}) MATCH (n) DETACH DELETE n //"` | `relation` 須被白名單拒絕；`id`/`title` 若允許特殊字元則必須全程參數化寫入與查詢，絕不執行任意 Cypher；原有節點不被刪除 |
| **IQ-15** | 匯入資料之 XSS 轉義 | 匯入節點 `title` 含 `<img src=x onerror=alert(1)>` 與 `<script>alert(2)</script>` | 透過 `ui.py` `render(data)` 渲染後，輸出 HTML/SVG 必須完整轉義為 `&lt;img...` 與 `&lt;script...`，無原生標籤注入 |

### H. 匯入後 Web UI 端對端操作
| 編號 | 測試項目 | 輸入 / 操作 | 預期驗收標準（Blocking） |
| :--- | :--- | :--- | :--- |
| **IQ-16** | 匯入後啟動 `ui.py` 完整操作流 | 以匯入後之 North Star 15 節點 `.rl` 啟動 `ui.py`（`127.0.0.1` 暫時埠） | 1. `GET /` 與 `GET /api/report` 回 `200`<br>2. Node.js 執行 `render(data)` 輸出有限 `viewBox`、15 個 `<rect>`、15 條邊，無 JS 例外<br>3. 同源 `POST /api/withdraw/E5` 回 `200`（`D1`=`direct`, `D2..D4`=`downstream`, `D5`=`none`）<br>4. 重啟 `ui.py` 後狀態持久<br>5. `POST /api/restore/E5` 清除旗標<br>6. 偽造 `Host` / Cross-Origin 仍回 `403` |

---

## 3. 合併門檻與後續實作銜接

- **合併阻斷門檻（Blocking Gate）**：`IQ-01` 至 `IQ-16` 除明確註記視 Schema 而定的項目（如 `IQ-05` 依必填策略二選一）外，其餘必須 **100% 通過**，且原有 Claude 套件與 `tests/independent/` 21 項基準測試不得退化。
- **後續自動化落地**：待 `claude/import` 提交 JSON Schema 與 CLI 實作後，Antigravity 將依本規格直接新增 `tests/independent/test_import_acceptance.py` 並產出 `IMPORT_ACCEPTANCE_REPORT.md`。
