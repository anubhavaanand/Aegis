# 03: Annotation export back to Phoenix

**What to build:** Push `AuditReport` findings as span annotations to Phoenix so findings appear in the Phoenix UI, keyed by trace/span IDs.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] Maps findings to Phoenix annotation format
- [ ] Posts annotations per span
- [ ] Idempotent (re-run safe)
- [ ] Offline tests with mocked HTTP
