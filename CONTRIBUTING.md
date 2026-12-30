# Contributing

Thanks for helping improve XTZ.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Run the app locally:

```bash
XTZ_DATA_DIR=./data xtz
```

The admin token is printed on first start. There is no default password.

## What to work on

- Bug fixes with a regression test
- Clearer setup docs
- Safer crawling, ingestion, or widget behaviour
- Small usability improvements to the dashboard or embed

Please keep the stack light: one process, SQLite, and no required GPU or extra services.

## Pull requests

1. Fork the repository and create a branch.
2. Keep branding in `xtz/brand.py`.
3. Add or update tests for ingestion, retrieval, auth, or chat when those paths change.
4. Run `pytest` before opening the pull request.
5. Describe the change and how you tested it.

## Design and content

Use original code, copy, and visuals. Do not add third-party product assets, fake testimonials, or invented usage numbers.

## Security

Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md). Do not open a public issue for an undisclosed vulnerability.
