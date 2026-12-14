# Maintainer Preflight

A small, offline release-readiness checker for open-source maintainers. It helps contributors spot missing repository infrastructure before a release or review, without uploading source code or requiring API tokens.

**Status:** early-stage v0.1.0. Adoption is not yet established. Feedback from maintainers is welcome.

## Quick start

Requires Python 3.10+; no third-party dependencies.

```sh
git clone https://github.com/buildthebuild/maintainer-preflight.git
cd maintainer-preflight
python preflight.py /path/to/your/repository
python preflight.py . --strict --json
python -m unittest -v
```

## Checks

| Check | Default gate |
|---|---|
| Nonempty README and license file | Required |
| Contribution guidance, security policy, changelog | Recommended |
| GitHub Actions workflow file | Recommended |

Exit code 0 means no blocking findings, 1 means required findings (or recommended findings with --strict), and 2 means an invalid repository or arguments. JSON output uses a versioned schema with stable check IDs.

This tool checks infrastructure presence only. It does not validate licensing obligations, audit source code, execute workflows, or certify security, quality, or OSS program eligibility.

## Maintainer use cases

- Catch missing release documentation in CI and before tagging.
- Produce consistent JSON for review tooling.
- Make first-time contributors' expectations visible.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and [CHANGELOG.md](CHANGELOG.md). The primary repository maintainer is @buildthebuild.

## Roadmap

- Configurable checks for different hosting platforms.
- Machine-readable annotations and baseline comparisons.
- Integration examples based on actual maintainer feedback.

MIT licensed.
