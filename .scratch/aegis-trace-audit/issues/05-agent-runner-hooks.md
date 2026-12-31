# 05: Agent runner hook SDK

**What to build:** Python hook SDK (pre/post tool) that emits OpenInference spans to a file/collector, so agent runs produce traces consumable by `aegis audit` without manual instrumentation.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] `@aegis.trace` decorator / context manager
- [ ] Emits tool/model spans to JSON file
- [ ] Works with simulated and real ADK runs
- [ ] Offline tests
