# 01: Live OTLP JSON/HTTP ingestion

**What to build:** A CLI command `aegis ingest-otlp` (and library function) that reads an OTLP JSON export file or directory and produces a normalized `Trace` using the existing parser, writing it to a path for downstream audit.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] Accepts single file or directory of OTLP JSON exports
- [ ] Reuses existing `parse_trace_file` / `parse_trace_dict`
- [ ] Writes normalized trace to `--out`
- [ ] Exit codes 0/2
