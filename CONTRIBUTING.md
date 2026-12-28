# Contributing to Cerebro Video Preflight

Issues and small pull requests with reproducible examples are welcome. Before opening
an issue, check whether the problem already exists and share your OS, Python
version, exact command, expected result, and actual result. Use a tiny synthetic
fixture or a sanitized example that you have permission to share.

Do not upload passwords, tokens, project files, personal records, copyrighted
media, private captions, or confidential production URLs. Remove metadata and
local paths from reports when necessary. If a potential security issue exposes
private data, redact the details and do not publish secrets.

Run the existing tests from the repository root:

```bash
python3 -m unittest discover -s tests -v
```

Keep changes explainable, read-only during inspection, and within the scope and
limitations in README.md. For any feature that makes network requests, preserve
explicit authorization and documented scope. Update both READMEs if user-visible
behavior changes. Contributions are licensed under MIT.
