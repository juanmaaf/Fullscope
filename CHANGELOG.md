# Changelog

Notable changes for people running Fullscope. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- Project skeleton: one container with the API and the web app, SQLite storage.
- Sign-in with one local account. **After upgrading:** open Fullscope and create the account with the setup code from `docker compose logs fullscope` ([self-hosting](docs/self-hosting.md#first-run)).
- Accounts: assets and liabilities, each with a type and a currency.
- Balances: record an account's balance on any date.
- Base currency, chosen once, and dated exchange rates you enter.
- Net worth: today's figure with the records behind each line, and a chart over time.
- Allocation: assets and liabilities by account type, with shares.
- Export all data to one JSON file, and import it into an empty install ([format](docs/export-format.md)).
- The interface in English and Spanish, following the browser's language.
- A new look: the Observatory palette and the IBM Plex Sans font, with a dark theme when the system prefers it.
