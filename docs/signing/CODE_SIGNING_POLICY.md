# Code signing policy

> Status: applied for. Until SignPath Foundation accepts the project, releases are **not** signed and Windows
> SmartScreen may warn. Every file can still be checked against `SHA256SUMS.txt` (itself signed with the
> project's Ed25519 update key).

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by
[SignPath Foundation](https://signpath.org/).

## What is signed

Only files built from this public repository by GitHub Actions on GitHub-hosted runners
([`.github/workflows/build.yml`](../../.github/workflows/build.yml)):

- `udm-wan-speed-monitor-<version>.exe` (the program, also inside the portable ZIP and the MSI)
- `UDM-WAN-Speed-Monitor-<version>.msi` (the installer)

The Microsoft Store package (MSIX) is signed by Microsoft, not through SignPath. No third-party binaries are
signed. Every signing request is created only for a release tag `v*` on `main` and must be approved manually.

## Team roles

| Role | Members |
|---|---|
| Committers and reviewers | [Marc Radler](https://github.com/maxxxxter) (repository owner) |
| Approvers | [Marc Radler](https://github.com/maxxxxter) |

All changes from people without commit rights are reviewed before they are merged. `main` is protected:
changes arrive only through pull requests with passing tests, secret scans (TruffleHog, Gitleaks) and CodeQL.
All team members use multi-factor authentication for GitHub and SignPath.

## Privacy

This program will not transfer any information to other networked systems unless specifically requested by the
user or the person installing or operating it. Details, including how to turn each connection off:
[PRIVACY.md](../../PRIVACY.md). The installer shows this notice before installation.

## System changes and removal

The installer (MSI) installs for the current user only, without administrator rights, and adds a Start menu
entry. Autostart is optional and off by default. Uninstall through Windows Settings › Apps; the portable
version is removed by deleting its folder.
