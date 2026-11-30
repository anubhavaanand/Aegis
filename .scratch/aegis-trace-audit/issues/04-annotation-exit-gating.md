# 04: Annotation export exit gating

**What to build:** CI exit codes and gating logic for annotation export (non-zero on export failure or policy violation), plus `--fail-on-findings` flag on audit.

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] `--fail-on-findings` flag
- [ ] Exit code 1 on non-MATCH findings
- [ ] Exit code 2 on export/IO errors
