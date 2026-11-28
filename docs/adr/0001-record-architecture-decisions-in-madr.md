---
status: accepted
date: 2026-11-28
decision-makers: Juanma
---

# Record architecture decisions in MADR

## Context and Problem Statement

Claude drafts most decisions and Juanma makes them. Each needs a short record of the options and why one won, so later contributors know why things are the way they are. The first round of decisions was long essays (one per layer); they were hard to keep current.

## Considered Options

* MADR 4.0.0, minimal template, one comparison table
* Nygard-style ADRs
* Long-form decision documents (the first round)

## Decision Outcome

Chosen option: "MADR 4.0.0, minimal template", because the considered options are a required section, and one table keeps each record short.

### Consequences

* Good, because every decision keeps its alternatives and trade-offs.
* Bad, because it's longer than Nygard. Mitigation: the minimal template and one table.

## More Information

* [MADR](https://adr.github.io/madr/). Process and index: [README.md](README.md).
