export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <a href="#/" className="flex items-center gap-2 text-ink no-underline">
      <svg
        width="18"
        height="18"
        viewBox="0 0 16 16"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.3"
        aria-hidden="true"
      >
        <path d="M3 13.5V5l5-2.5L13 5v8.5M3 13.5h10M6 13.5V9h4v4.5" />
      </svg>
      {!compact && <span className="text-[14px] font-semibold">Storey</span>}
    </a>
  );
}

export function formatBytes(n: number) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 ** 2).toFixed(1)} MB`;
}
