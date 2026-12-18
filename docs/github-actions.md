# GitHub Actions

- `actions/checkout` v7.0.1 can check out a second repository into a sub-folder with `repository`, `ref` and `path`. ([Checkout multiple repos side by side](https://github.com/actions/checkout#checkout-multiple-repos-side-by-side))
- `astral-sh/setup-uv` v10.4.2 installs a fixed uv version with the `version` input. ([setup-uv README](https://github.com/astral-sh/setup-uv#inputs))
- `actions/upload-artifact` v7.0.2 keeps `articles.json` from each run for download. ([upload-artifact README](https://github.com/actions/upload-artifact))
- Actions are pinned to full commit SHAs, as GitHub recommends. ([Security hardening: using third-party actions](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions#using-third-party-actions))
