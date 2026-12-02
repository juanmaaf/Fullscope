---
status: proposed
date: 2026-12-02
decision-makers: Juanma
---

# Releases: SemVer git tags that self-hosters build from

## Context and Problem Statement

Self-hosters update with `git pull && docker compose up --build -d` ([ADR-0006](0006-one-container-with-docker-compose.md)), so they run whatever is on `main`, which is work in progress. How is a release marked and numbered, how does a self-hoster move to one, and do we publish a Docker image per release?

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks | Outbound call |
|---|---|---|---|---|---|---|
| Track `main` (today) | No releases | `git pull`, then rebuild | None | None | Every merge reaches users, including half-finished stages | No |
| SemVer git tags + GitHub Releases, built from source | A tag such as `v0.1.0` marks a release; notes come from `CHANGELOG.md` | Check out the latest tag, then rebuild | Tag and release by hand, a few minutes per release | Git tags only | A moved or deleted tag; see Consequences | No |
| The same, plus an image on GHCR per tag | Compose pulls `ghcr.io/…:0.1.0` instead of building | No clone or local build: edit the version, `docker compose pull` and `up -d` | A release workflow with `packages: write`, multi-arch builds (arm64 for small home servers), and a published artifact to keep safe | GHCR, which is easy to leave | Supply chain: a compromised workflow publishes a bad image to every user | No from the app; users pull from GHCR, as they clone from GitHub today |
| CalVer tags (e.g. `v26.12.0`) | The date shows how old a release is | Same as tags | Same as tags | None | The number shows age, not what changed or whether an upgrade needs user action | No |
| Automated releases ([release-please](https://github.com/googleapis/release-please)) | A bot opens release PRs from Conventional Commits and writes the changelog | Same as tags | A bot, a commit convention, and a generated changelog that replaces the hand-written one | The commit convention | More moving parts than one person needs | No |

## Decision Outcome

Recommended option: "SemVer git tags + GitHub Releases, built from source", because it stops `main` from reaching users with the least new machinery: no workflow, no registry, no new permissions. Pending Juanma's decision.

### Consequences

* Good, because a release is a deliberate act: Juanma tags a commit on `main` once a stage closes.
* Good, because the version says what kind of change a release is. [SemVer](https://semver.org/) is `MAJOR.MINOR.PATCH`; while MAJOR is `0` anything may change, so we stay on `0.x` until the data format is stable, with our own rule: MINOR is a stage (V1 is `v0.1.0`, V2 `v0.2.0`) and may need user action, listed in `CHANGELOG.md`; PATCH is a fix to a release (`v0.2.1`) and never needs action.
* Good, because `CHANGELOG.md` already follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). A release renames `[Unreleased]` to `[0.1.0] - <date>`, and that section is the release notes.
* Good, because tags can be locked. [Immutable releases](https://docs.github.com/en/code-security/supply-chain-security/understanding-your-software-supply-chain/immutable-releases) stop a release's tag from moving or being deleted. Not verified: whether the setting is available on this plan. A tag ruleset on `v*` ([rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)) is the fallback.
* Bad, because the update steps change, and so does the "`git pull` upgrades" rule. The new steps are `git fetch --tags && git checkout <latest tag> && docker compose up --build -d`. Anyone still tracking `main` keeps working; `docs/self-hosting.md` and `CHANGELOG.md` say how to switch. Switch only to a tag at or after your current commit (in practice, the next release): an older tag may lack a migration your database already has, and the container then fails at startup.
* Bad, because self-hosters still build the image themselves, which is slow on small machines.

## More Information

* Track `main` lost because every merge reaches users. CalVer lost because the number says nothing about the kind of change; SemVer's MINOR and PATCH do, with the `0.x` rule above. release-please lost on moving parts for one maintainer.
* The GHCR image lost for now, not for good. Comparable apps such as [Immich](https://github.com/immich-app/immich) and [Actual Budget](https://github.com/actualbudget/actual) publish images, and that's what most self-hosters expect. It is a separate CI change, needing its own review of the publishing workflow and its permissions. Revisit when the data format is stable (`v1.0.0`), or when self-hosters ask for it. Tags come first either way: an image is built from a tag.
