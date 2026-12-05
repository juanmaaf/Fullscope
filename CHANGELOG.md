# Changelog

Notable changes for people running Fullscope. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions: [ADR-0014](docs/adr/0014-releases-as-semver-git-tags.md).

## [Unreleased]

### Added

- Pages with navigation: Overview, Accounts, each account's balances, Exchange rates and Settings, each at its own URL.
- The interface in English and Spanish, following the browser's language.
- Amounts, percentages and dates in the interface language's format. Amounts and rates are typed with its decimal separator (`1234,56` in Spanish).
- A new look: the Observatory palette, the IBM Plex Sans font, a logo and favicon, and a dark theme when the system prefers it.

### Changed

- Updates come from release tags, not `main`. **To switch:** follow [Move from `main` to releases](docs/self-hosting.md#move-from-main-to-releases).

## [0.1.0] - 2026-12-05

### Added

- Project skeleton: one container with the API and the web app, SQLite storage.
- Sign-in with one local account. **After upgrading:** open Fullscope and create the account with the setup code from `docker compose logs fullscope` ([self-hosting](docs/self-hosting.md#first-run)).
- Accounts: assets and liabilities, each with a type and a currency.
- Balances: record an account's balance on any date.
- Base currency, chosen once, and dated exchange rates you enter.
- Net worth: today's figure with the records behind each line, and a chart over time.
- Allocation: assets and liabilities by account type, with shares.
- Export all data to one JSON file, and import it into an empty install ([format](docs/export-format.md)).

[Unreleased]: https://github.com/juanmaaf/Fullscope/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/juanmaaf/Fullscope/releases/tag/v0.1.0
