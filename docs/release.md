# Release process

Use this checklist before tagging or publishing a release.

## Preflight

```bash
make check
python3 scripts/public_safety_scan.py
```

Build artifacts into a temporary folder:

```bash
python3 -m build --outdir /private/tmp/apple-ads-cli-dist
```

Smoke-test a fresh install from the built wheel:

```bash
python3 -m venv /private/tmp/apple-ads-cli-install-venv
/private/tmp/apple-ads-cli-install-venv/bin/python -m pip install /private/tmp/apple-ads-cli-dist/apple_ads_cli-0.1.0-py3-none-any.whl
HOME=/private/tmp/apple-ads-cli-install-home /private/tmp/apple-ads-cli-install-venv/bin/apple-ads --json doctor
/private/tmp/apple-ads-cli-install-venv/bin/apple-ads --version
```

## GitHub release

After the repository is public and CI is green:

```bash
git tag v0.1.0
git push origin v0.1.0
```

Create a GitHub release named `v0.1.0` with the CHANGELOG summary.

## PyPI

This project is source-install first. Publish to PyPI only after the GitHub release is stable.

Before PyPI publish:

- Confirm the package name is available.
- Add trusted publishing or a scoped PyPI token.
- Build from a clean checkout.
- Upload with `twine`.
