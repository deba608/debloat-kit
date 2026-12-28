# Security policy

## Supported versions

Only the [latest release](https://github.com/deba608/debloat-kit/releases/latest) receives security fixes. Please update before reporting.

## Reporting a vulnerability

Please do not report security problems in public issues, discussions or pull requests.

Use **[Report a vulnerability](https://github.com/deba608/debloat-kit/security/advisories/new)** on the repository's **Security** tab. Include:

- the version (`debloat --version`) and whether you used the Windows, macOS or Linux app or a source install
- what an attacker could do, and what they need first (for example, another local user, or a web page open in the same browser)
- steps to reproduce, or a proof of concept

The maintainer aims to reply within 7 days. Please keep the details private until a fix is released.

## What is in scope

- The local browser page and its API (`debloat ui`)
- Downloading and checking ADB Platform-Tools and the UAD-ng list
- Commands sent to a phone over ADB, and PowerShell, winget and registry changes on Windows
- The backup files in `~/.debloat-kit/`
- The release workflow and the published Windows, macOS and Linux apps

Out of scope: problems that need an attacker who already controls your user account, and changes you make yourself outside Debloat Kit.

## How Debloat Kit protects you

- The browser page listens only on `127.0.0.1`, opens with a one-time token, and refuses requests with an unexpected `Host` or `Origin`.
- ADB Platform-Tools are downloaded only after you accept Google's license, and are checked against the checksum in Google's package metadata.
- The UAD-ng list comes from a pinned commit and is checked against a SHA-256 before use.
- Release executables are built by GitHub Actions from a tagged commit and published with a SHA-256 checksum.
- Core system packages and Windows components are refused even when named, and backups are written before every change.
