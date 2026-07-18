## Summary

What changed?

## Safety

- [ ] No credentials, private local paths, or real Apple Ads IDs are committed.
- [ ] New or changed write paths are dry-run first.
- [ ] `--json` output remains stable and machine-readable.
- [ ] Pagination or partial-read behavior is documented for new reads.

## Verification

- [ ] `make check`
- [ ] `python scripts/public_safety_scan.py`
- [ ] Package build or install smoke test, if packaging changed.
