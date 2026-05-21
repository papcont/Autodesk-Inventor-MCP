# crashes.db schema

The crash store is a single denormalized fact table (`bundles`) plus a `meta`
key/value table. Schema version is stored in `meta('schema_version')`.

At expected scale (50–500 bundles), denormalized is dramatically simpler than
a star schema and queries stay fast. The full `findings.json` blob is kept
per row so we can re-derive normalized projections without re-ingesting.

## `bundles` table

| Column | Type | Source (findings.json) | Notes |
|---|---|---|---|
| `bundle_id` | TEXT PK | `bundle.id` | CER bundle's own numeric id. Upsert key. |
| `input_path` | TEXT | `bundle.input_path` | Where the zip lived when analyzed |
| `crash_time_utc` | TEXT | `bundle.crash_time_utc` | From minidump header — authoritative |
| `ingested_at_utc` | TEXT | (generated) | When `analyze_bundle.py --db` ran |
| `product_name` | TEXT | `product.name` | "Autodesk Inventor" |
| `product_version_label` | TEXT | `product.version_label` | e.g. "2025 Production Candidate" |
| `product_build` | TEXT | `product.build` | e.g. "294407000 AIPSA" |
| `product_registry_version` | TEXT | `product.registry_version` | e.g. "2025" |
| `locale` | TEXT | `product.locale` | e.g. "1033" |
| `clr_version` | TEXT | `runtime.clr_version` | e.g. "8.0.26" |
| `dotnet_runtime_installed` | TEXT | `runtime.dotnet_runtime_installed` | From Install.db |
| `exception_code` | TEXT | `crash.exception_code` | Almost always `0xE0434352` for managed |
| `exception_type` | TEXT | `crash.exception_type` | e.g. `System.InvalidCastException`; null if not captured |
| `exception_message` | TEXT | `crash.exception_message` | Almost always null (heap not in dump) |
| `crash_address` | TEXT | `crash.crash_address` | e.g. `0x00007FFCE1EB79DA` |
| `crash_module_native` | TEXT | `crash.crash_module_native` | Usually `KERNELBASE.dll` (the CLR bridge) |
| `top_managed_frame` | TEXT | `crash.managed_stack[0]` | First frame of the CLR stack — the bug site |
| `managed_stack_depth` | INTEGER | (derived) | Length of `managed_stack` |
| `faulting_module_path` | TEXT | `crash.faulting_module_path` | Full Windows path to the offending DLL |
| `faulting_module_name` | TEXT | (derived basename) | Filename only — what the bar chart uses |
| `last_command` | TEXT | `runtime.last_command` | Last Inventor command before crash |
| `last_request` | TEXT | `runtime.last_request` | Last Inventor request |
| `active_document` | TEXT | `runtime.active_document` | Doc path at crash time |
| `session_length_s` | INTEGER | `runtime.session_length_s` | Seconds since Inventor started |
| `session_start_count` | INTEGER | `runtime.session_start_count` | Lifetime Inventor sessions on this install |
| `session_clean_close_count` | INTEGER | `runtime.session_clean_close_count` | Sessions that exited cleanly |
| `crashes_counter` | INTEGER | `runtime.crashes_counter` | Recurrence counter from the CER bundle |
| `gdi_at_crash` | INTEGER | `runtime.handles.gdi_at_crash` | GDI handle count at crash time |
| `user_at_crash` | INTEGER | `runtime.handles.user_at_crash` | USER handle count at crash time |
| `gdi_peak` | INTEGER | `runtime.handles.gdi_peak` | Peak GDI handle count |
| `user_peak` | INTEGER | `runtime.handles.user_peak` | Peak USER handle count |
| `gpu` | TEXT | `runtime.hardware.gpu` | e.g. "NVIDIA RTX 2000 Ada Generation" |
| `system_model` | TEXT | `runtime.hardware.system_model` | e.g. "Dell Pro Max Tower T2 FCT2250" |
| `findings_json` | TEXT NOT NULL | (full document) | Raw `findings.json` for re-derivation |

## Indexes

```sql
CREATE INDEX idx_bundles_exception_type   ON bundles(exception_type);
CREATE INDEX idx_bundles_faulting_module  ON bundles(faulting_module_name);
CREATE INDEX idx_bundles_product_version  ON bundles(product_version_label);
CREATE INDEX idx_bundles_crash_time       ON bundles(crash_time_utc);
```

The indexes correspond to the dashboard's three group-bys plus the timeline
order. If you add a new viz, consider whether it needs another index.

## Querying

Always use the helper functions in `crash_store.py` rather than raw SQL — they
keep the projection consistent across both skills:

- `total_bundles(conn)` → int
- `top_exception_types(conn, limit=10)` → `[{exception_type, count}]`
- `top_faulting_modules(conn, limit=10)` → `[{faulting_module_name, count, example_path}]`
- `version_breakdown(conn)` → `[{version_label, build, count}]`
- `list_bundles(conn, limit=200, offset=0)` → flat rows for the bundles table

For one-off queries the helpers don't cover, open the connection with
`crash_store.open_store(db_path)` and use the standard `sqlite3.Connection`
API. `row_factory` is already set to `sqlite3.Row` so you get dict-like rows.

## Upsert semantics

`upsert_findings(conn, findings_dict)` uses `INSERT ... ON CONFLICT(bundle_id)
DO UPDATE SET ...` so re-analyzing the same bundle replaces its row in place.
This means it's always safe to re-run `inventor-cer-analyzer --db` on a
bundle you've already seen — you'll never get duplicates and the freshest
findings always win.
