# 02: Arize Phoenix export client

**What to build:** A client module that fetches spans by trace ID from a running Arize Phoenix instance (HTTP API) and returns a `Trace`, gated behind an optional dependency, with offline fallback to fixtures.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Fetches spans by trace ID from Phoenix REST API
- [ ] Normalizes via existing parser
- [ ] Graceful error on unreachable Phoenix
- [ ] Offline tests with mocked HTTP
