# Contributing to QueryLoom

Start with a [bug report or proposal](https://github.com/SecurityDiscovery/QueryLoom/issues/new/choose) for changes that affect users. Small corrections can go straight to a pull request. Report suspected vulnerabilities through the [security policy](SECURITY.md).

## Before opening a pull request

1. Read the [code of conduct](CODE_OF_CONDUCT.md) and follow the [development setup](README.md#development).
2. Keep the change focused. Use synthetic data and offline tests. Remove credentials, private URLs and identifying information from examples and logs.
3. Include a regression test for behavior changes. Update any affected documentation and compatibility claims.
4. Run the checks below from the repository root.

```sh
uv sync --locked
uv run --locked ruff format --check
uv run --locked ruff check
uv run --locked mypy
uv run --locked pytest
```

Describe the user-visible change, how you verified it, and any compatibility impact. Explain changes to dependencies and include the corresponding lockfile update.

## Licensing

Submit only material you have the right to contribute under [GPL-3.0-only](LICENSE). Keep applicable copyright notices and identify any third-party material, its source and its license in the pull request.
