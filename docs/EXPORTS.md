# Exports (Phase 7A/7B)

Exports are generated **by the backend, deterministically, without a browser and without AI**. No DeepSeek key is
needed. Every number comes from the BI engine (`dashboard_engine`), the same source the dashboard viewer uses.

## What is exported: the saved dashboard
`ExportDataBuilder` reads the **saved** dashboard and applies its **saved** filter defaults. The dialog sends the
`expected_version` the person is looking at; a mismatch is refused (`422 export_invalid`) rather than silently exporting another
version. If the editor has unsaved changes the dialog says so and exports the saved version only. Runtime filter
values, cross-filter selections and drills are not part of an export.

## Formats
| Format | Scope | Options | Notes |
| --- | --- | --- | --- |
| PDF (ReportLab) | whole dashboard, selected pages, one widget | landscape/portrait, A4/Letter, light/dark, layout Executive/Standard/Compact | title, page titles, KPIs, charts, tables, export date, "Page n of N"; tables continue across pages with repeated headers; no blank pages |
| PNG (Pillow/matplotlib) | one page or one widget | 1x/2x/3x, light/dark | KPI+chart+table rendering; tables show the first rows that fit (disclosed on the image) |
| PPTX (python-pptx) | whole dashboard or pages | light/dark theme, optional title and summary slide | 16:9. KPI/table text and shapes and **native, editable charts**. Image charts are never claimed to be editable. The *layout* option does not apply to PPTX |
| XLSX (openpyxl) | whole dashboard | — | sheets only where data exists: Dashboard Summary, KPI Summary, Chart Data, Table Data, Applied Filters, Data Quality Summary; header styling, widths, number/date formats, frozen headers, Excel tables with filters; empty stays empty (never 0); formula-injection protected |
| CSV | one widget (chart or table) | "displayed" or "underlying" values | UTF-8, RFC-4180 escaping, leading zeros kept, dates ISO, empty stays empty, formula-injection protected. The label states its scope; it never claims to contain all source records |

Formula-injection protection: text that begins with `=`, `+`, `-`, `@`, tab or CR (and is not a plain number) is prefixed
with an apostrophe in both XLSX and CSV (`tabular.csv_safe`). Record-table cells arrive as text from the engine and stay text in XLSX/CSV.

## API
- `POST /api/v1/dashboards/{id}/export` → `201 ExportRead` (synchronous; the file exists when it returns).
- `GET /api/v1/exports/{id}` → status, filename, size, version, scope label, expiry, error.
- `GET /api/v1/exports/{id}/download` → the file (`Content-Disposition: attachment`, `Cache-Control: no-store`).
All three require a session and at least Viewer access to the dashboard. Export requests are written to the audit trail.

## Limits, cleanup, errors
`EXPORT_TTL_MINUTES` (60), `EXPORT_MAX_BYTES` (100 MiB), `EXPORT_MAX_CONCURRENT` (2; more get `429 export_busy`),
`EXPORT_TIMEOUT_SECONDS` (90). Max 20 pages / 60 widgets per export. Files live in `StorageService` and are deleted
after expiry; expired downloads return `410 export_expired` with a plain message. Failures are recorded as failed exports with a clear
message (never a stack trace, path or SQL).

## UI
Dashboard toolbar → **Export**. One dialog for all formats: real states (preparing → ready/failed), download through an
authenticated `fetch` (blob), retry on failure. **Stop waiting** only stops the browser waiting: generation is
synchronous on the server and cannot be interrupted, and the finished file simply expires.

## Known limitations
- Cancel is client-side only (see above).
- Charts in PDF/PNG are drawn with matplotlib and look slightly different from the ECharts in the browser.
- PNG tables show only the rows that fit.
- Exports use the saved dashboard, not unsaved edits or runtime filters.
- No scheduled or emailed exports.


## Large-table review (Phase 7.1)
- Table widgets export at most **1,000 rows** each; the cut is reported in the file and the UI, never hidden (test:
  `test_a_table_above_the_row_limit_is_cut_at_the_limit_and_says_so`). Charts are limited by their category limit.
- Measured on the live stack with a 200,000-row worksheet (4 widgets, 2 pages): PDF 19.6 s, PNG 18.0 s, PPTX 18.2 s,
  XLSX 18.4 s, CSV (single widget) 8.8 s; public results for one page 8.9 s. Output sizes are small (≤ 280 KiB) because tables
  are capped. Time is dominated by the BI engine re-scanning the worksheet per widget, not by rendering.
- Assessment: correct and bounded, but **not fast** at this size (the default render timeout is 90 s, two renders run at once).
  Treat ~200k rows × a handful of widgets as the tested ceiling; larger workbooks were not tested. No result caching exists.
