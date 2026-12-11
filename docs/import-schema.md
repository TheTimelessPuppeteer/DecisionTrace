# DecisionTrace graph import format — `decisiontrace.graph` version 1

`python app.py --db NEW_STORE.rl import-json GRAPH.json` validates a JSON document and publishes it as a **new** Relate store. See `examples/custom.json` for a complete synthetic example.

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

- `id` and `title` must be non-blank strings with no control characters.
  - `id`: at most 200 characters.
  - `title`: at most 500 characters.
- **IDs are unique across all three collections.** For example, a claim can't reuse an evidence ID.
- IDs may contain spaces, `/`, quotes and Unicode. They are stored verbatim and work in the UI.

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
- **Input:** the file must be UTF-8 and at most 10 MB.
- **Size:** at most 10,000 nodes and 50,000 relationships.
- **Strict JSON:** duplicate keys inside an object are rejected, and so are `NaN` and `Infinity`.
- **Error reporting:** validation reports every problem it finds, located with JSON paths such as `evidence[2].status`, up to 50 messages per run.

## How the import writes
1. **Validate first.** The whole document is validated before anything is written. On any error the command exits 1, and no destination file or directory is created.
2. **Never overwrite.** The destination must not exist; any existing path, even a dangling symlink, is refused. The committed `data/decisions.rl` is therefore protected: running `import-json` without `--db` is refused.
3. **Write to a temporary store.** The graph is written in one transaction to a temporary store in a hidden staging directory next to the destination. Every statement is a fixed string, so labels and relationship types come from a whitelist in `graph_import.py`, and all values are passed as Cypher parameters.
4. **Verify.** The temporary store is reopened read-only and compared with the input node by node (label, id, title, status) and edge by edge.
5. **Publish.** The store is published with an atomic hard link (`os.link`), which fails rather than replacing a file that appeared in the meantime.
6. **Clean up.** The staging directory is always removed, whether the import succeeds or fails.

## After import
The new store behaves like any other:
- `python app.py --db NEW_STORE.rl report | withdraw ID | restore ID`
- `python ui.py --db NEW_STORE.rl`

The same 8-hop limit, conservative flagging and direct/downstream rules apply.
