---
status: proposed
date: 2026-11-30
decision-makers: Juanma
---

# Charts: Recharts for the net worth chart, HTML bars for allocation

## Context and Problem Statement

V2 needs a better net worth chart (#49): steps on each date, axes with dates and amounts formatted per language, hover and keyboard focus showing a point's values, a text alternative, light and dark themes, readable on a phone. Allocation (#50) shows amounts and shares by type. Today both are hand-made (an SVG step path, CSS bars). Do we keep that or adopt a library? Constraints: no CDNs ([ADR-0008](0008-local-only-no-outbound-calls.md)); amounts are decimal strings ([ADR-0004](0004-sqlite-money-as-integer-minor-units.md)), so a library may place pixels from numbers but never produces a displayed figure.

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks | Outbound call |
|---|---|---|---|---|---|---|
| Hand-made SVG (today) | Full control; we add axis ticks, a tooltip, keyboard focus and resizing | None | No deps; we own and test the axis and interaction code | None | Accessible keyboard interaction and good ticks are easy to get wrong | No |
| [Recharts](https://recharts.github.io/en-US/api/Line) | React components in SVG: `<Line type="stepAfter">`, axes with a `tickFormatter`, `<Tooltip>`, responsive size; keyboard navigation on by default since 3.0 ([release notes](https://github.com/recharts/recharts/releases/tag/v3.0.0)) | None | One package, about ten deps (Redux Toolkit, immer and others) | Chart code in its components | Keyboard support with screen readers has open issues ([#4662](https://github.com/recharts/recharts/discussions/4662)); heavier bundle | No |
| [visx](https://airbnb.io/visx/) | Low-level D3-based React primitives (scales, axes, shapes, tooltip) | None | Many small packages; we compose the chart | Medium | More code than Recharts for the same chart | No |
| [uPlot](https://github.com/leeoniya/uPlot) | Very small, fast canvas time series | None | No deps; not React, needs a wrapper | Medium | Canvas: the text alternative and keyboard access are ours to build | No |
| [Chart.js](https://www.chartjs.org/docs/latest/general/accessibility.html) | Canvas charts with stepped lines, tooltips, axes | None | One package plus a React wrapper | Medium | Canvas carries no accessible content; we supply it ourselves | No |

## Decision Outcome

Recommended option: "Recharts for the net worth chart, HTML bars for allocation", because Recharts gives steps, axes, tooltip, keyboard focus and resizing as declarative React components in SVG (themeable with CSS variables), and it is what comparable apps use. Allocation stays a list with CSS bars: it reads best as text with amounts and shares, needs no chart library, and is accessible as a plain list. Pending Juanma's decision.

### Consequences

* Good, because #49's interaction and axis criteria come from the library, not our code.
* Good, because the chart is SVG: theme colours are CSS variables, and tests can query it in jsdom given a fixed size (jsdom lacks `ResizeObserver`, which the responsive wrapper uses, so tests stub it or pass a width).
* Bad, because Recharts pulls about ten dependencies, plus its `react-is` peer, into the bundle; acceptable for an app served from the local machine.
* Amounts reach Recharts as `Number` only to place points. The tooltip shows the point's API decimal string, formatted per language (ADR-0011). Axis ticks are round values Recharts picks for scale; `tickFormatter` formats them with `Intl.NumberFormat`. They label the scale, not a recorded figure.
* The chart also gets a text alternative we write (#49); we don't rely on the library's accessibility alone.

## More Information

* Hand-made SVG lost because #49 asks for ticks, a keyboard-reachable tooltip and resizing, which is the code a library has already tested. Kept for allocation, where there is no axis.
* visx lost: the same SVG result with more of our own code. uPlot and Chart.js lost: canvas makes theming and accessibility our job.
* Comparable apps: [Actual Budget](https://github.com/actualbudget/actual/blob/master/packages/desktop-client/package.json) depends on `recharts`.
* Not verified: Recharts' keyboard behaviour with each screen reader; checked by hand in the V2 manual test.
* Revisit if the bundle size matters or V3+ needs charts Recharts can't draw.
