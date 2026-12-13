# Contributing

Local Memory Bridge is an early Windows-supported MCP project. Small, useful improvements and reports of failed trials are welcome. You do not need to contribute code to help.

## Start with a synthetic trial

Follow the [Windows trial](docs/WINDOWS_TRIAL.md), then submit a [trial report](https://github.com/zeyadelshreef99/local-memory-bridge/issues/new?template=trial_report.yml). For larger changes, open an issue describing the problem and intended behavior before implementing it. Explain your connection to a project when recommending an integration.

## Development

```powershell
python scripts/bootstrap.py
python scripts/run.py test
python scripts/run.py ruff check src tests scripts
python scripts/run.py ruff format --check src tests scripts
python scripts/run.py build
```

Use Python 3.12 or newer. Windows exercises production DPAPI handling. Linux tests use explicit fixture keys; they do not imply a supported Linux production key backend.

Keep pull requests focused. Describe the concrete behavior, why it matters, and checks you actually ran. Add a meaningful regression test for a behavior change; documentation fixes can use link and command verification. AI-assisted contributions are welcome: review the output, disclose the assistance in your PR, and verify the behavior you claim.

Use synthetic fixtures only. Do not commit real histories, vaults, keys, client configuration, exported notes, patient data or credentials. See [SECURITY.md](SECURITY.md) for private security reporting. Be considerate, discuss behavior rather than people, and give other contributors room to ask questions.

Contributions are licensed under the project's [MIT license](LICENSE).
