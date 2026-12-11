# DecisionTrace graph import format — `decisiontrace.graph` version 1

`python app.py --db NEW_STORE.rl import-json GRAPH.json` validates a JSON document and publishes it as a **new** Relate store. See `examples/custom.json` for a complete fictional example. `examples/north-star-team.json` is the North Star dataset: A demonstration dataset modeled on DecisionTrace's public GitHub development history, with simulated evidence-withdrawal scenarios.

## Document
```json
{
  "schema": "decisiontrace.graph",
  "version": 1,
  "description": "optional free text",
  "evidence":      [{"id": "EV-1", "title": "Load test passed", "status": "valid"}],
  "claims":        [{"id": "CL-1", "title": "Backend handles launch traffic"}],
  "decisions":     [{"id": "DEC-1", "title": "Keep current capacity"},
                    {"id": "DEC-2", "title": "Open public beta"}],
  "relationships": [{"type": "SUPPORTS",   "from": "EV-1",  "to": "CL-1"},
                    {"type": "RELIES_ON",  "from": "DEC-1", "to": "CL-1"},
                    {"type": "DEPENDS_ON", "from": "DEC-2", "to": "DEC-1"}]
}
```

| Field | Rule |
|---|---|
| `schema` | Required. Must be exactly `"decisiontrace.graph"`. |
| `version` | Required. Must be the integer `1`, not `"1"` or `true`. |
| `description` | Optional string. It is not stored. |
| `evidence`, `claims`, `decisions`, `relationships` | Required arrays. They may be empty, but the graph must contain at least one node. |
| any other top-level field | Rejected. |

## Nodes
| Collection | Relate label | Fields (all required, no others allowed) |
|---|---|---|
| `evidence` | `Evidence` | `id`, `title`, `status` (`"valid"` or `"withdrawn"`) |
| `claims` | `Claim` | `id`, `title` |
| `decisions` | `Decision` | `id`, `title` |

- `id` and `title` must be non-blank strings.
  - `id`: at most 200 characters.
  - `title`: at most 500 characters.
  - No control characters: C0 (U+0000–U+001F), DEL, or C1 (U+0080–U+009F).
  - No unpaired surrogates, such as a lone `\ud800` escape. These aren't valid Unicode, so they can't be stored or displayed faithfully. Properly paired escapes, such as `\ud83d\ude00` for 😀, are fine.
  - **Known limitation (Unicode BiDi / `Cf` format characters):** validation rejects `Cc` control characters and `Cs` surrogates, but does **not** reject Unicode `Cf` format characters such as bidirectional overrides (`U+202E`). HTML escaping in `ui.py` prevents HTML/script injection, **not** Unicode visual spoofing (BiDi text reordering) risks. Accepted as a non-blocking known limitation for local developer JSON imports.
- **IDs are unique across all three collections.** For example, a claim can't reuse an evidence ID.
- **`.` and `..` are reserved and can't be used as IDs.** Browsers treat these URL path segments as "this directory" and "parent directory" and rewrite them, even when percent-encoded as `%2E`, before a request is sent. The UI's Withdraw and Restore buttons could therefore never reach such an evidence item.
- Other IDs work in the UI and are stored verbatim. These were verified in real Chrome:
  - spaces, `/`, `\`, `?`, `#` and `%`
  - IDs that merely contain dots, such as `...`, `.a` or ` . `
  - Unicode
  - names of JavaScript object members, such as `__proto__`, `constructor` and `toString`

## Relationships
Each relationship is `{"type", "from", "to"}`, and no other fields are allowed. `from` and `to` must be IDs of nodes declared in the same document.

| `type` | `from` | `to` | Meaning |
|---|---|---|---|
| `SUPPORTS` | Evidence | Claim | The evidence supports the claim. |
| `RELIES_ON` | Decision | Claim | The decision directly relies on the claim. |
| `DEPENDS_ON` | Decision | Decision | The first decision depends on the second. |

These are rejected:
- any other type, including lowercase variants
- the wrong direction or node kinds
- references to undeclared nodes
- a decision that `DEPENDS_ON` itself
- the same `(type, from, to)` given twice

Cycles longer than one hop are allowed. The traversal terminates on them, as it does for the built-in graph.

## Limits and parsing
- **Input:** the file must be UTF-8 without a byte-order mark, and at most 10 MB.
  - Rejected with a byte offset: invalid UTF-8, including UTF-16 files, overlong sequences, encoded surrogates and truncated sequences.
- **Size:** at most 10,000 nodes and 50,000 relationships.
- **The limits are not benchmarked.** They are conservative defaults that keep a single import bounded, not measured capacities. Import time and memory at these sizes have not been measured.
- **Strict JSON:** duplicate keys inside an object are rejected, and so are `NaN` and `Infinity`.
- **Error reporting:** validation reports every problem it finds, located with JSON paths such as `evidence[2].status`, up to 50 messages per run.

## How the import writes
1. **Validate first.** The whole document is validated before anything is written. On any error the command exits 1, and no destination file or directory is created.
2. **Never overwrite.** The destination must not exist; any existing path, even a dangling symlink, is refused. The committed `data/decisions.rl` is therefore protected: running `import-json` without `--db` is refused.
3. **Write to a temporary store.** The graph is written in one transaction to a temporary store in a hidden staging directory next to the destination. Every statement is a fixed string, so labels and relationship types come from a whitelist in `graph_import.py`, and all values are passed as Cypher parameters.
4. **Verify.** The temporary store is reopened read-only and compared with the input node by node (label, id, title, status) and edge by edge.
5. **Publish.** The store is published with an atomic hard link (`os.link`), which fails rather than replacing a file that appeared in the meantime.
6. **Clean up.** The staging directory is always removed, whether the import succeeds or fails.

### Errors and exit codes
| Exit | Meaning | Is there a store at `--db`? |
|---|---|---|
| 0 | Imported. stderr says `Imported N nodes and M relationships into PATH`, and stdout has the JSON report. | Yes |
| 1 | `Import refused; nothing was written`: the input is invalid or unreadable, or the destination exists. | No. Anything already at that path is untouched. |
| 1 | `Import failed; nothing was written`: a Relate error or a filesystem error, for example the parent directory isn't writable, a path component is a file, or hard links aren't supported. | No |
| 3 | The import succeeded, but the report printed afterwards failed. stderr says so after the `Imported …` line. | **Yes.** Don't re-import; run `python app.py --db PATH report`. |

On exit 1, parent directories that `import-json` created for `--db` may remain, but they are empty.

## After import
The new store behaves like any other:
- `python app.py --db NEW_STORE.rl report | withdraw ID | restore ID`
- `python ui.py --db NEW_STORE.rl`

The same 8-hop limit, conservative flagging and direct/downstream rules apply.
