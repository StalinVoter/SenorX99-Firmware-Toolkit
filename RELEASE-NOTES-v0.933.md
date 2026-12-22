# SenorX99 v0.933

- The Windows downloader now uses the Windows certificate chain engine to verify HTTPS connections, including GitHub release redirects.
- Download errors identify the failing hostname. Session logs record redirects and verified certificate issuers when available.
- The ChangeLogo download uses a working, commit-pinned source for the same verified executable.

Tool downloads still have to match their pinned sizes and SHA-256 hashes before installation.
