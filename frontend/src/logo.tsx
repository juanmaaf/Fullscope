// The Fullscope mark: a lens with a rising line ending in an arrow.
// The ring takes the text colour and the line the accent, so both follow the theme.
// public/favicon.svg draws the same paths with fixed colours. public/*.png and docs/design/logo-*.png
// are renders of it: regenerate them when the mark changes.
export function Logo({ size }: { size: number }) {
  return (
    <svg viewBox="0 0 48 48" width={size} height={size} aria-hidden="true" className="shrink-0">
      <circle cx="24" cy="24" r="19" fill="none" stroke="currentColor" strokeWidth="3.5" />
      <path
        d="M12 31 L19 24 L25 28 L34 16.75 M28.1 18 L34 16.75 L34.1 22.75"
        fill="none"
        stroke="var(--color-accent)"
        strokeWidth="3.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

// The mark plus the name, for the header.
export function Wordmark() {
  return (
    <span className="inline-flex items-center gap-2 text-xl font-semibold tracking-tight">
      <Logo size={28} />
      Fullscope
    </span>
  );
}
