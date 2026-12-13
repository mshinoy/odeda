// A small corner note in the dev preview only: which branch is on :5173 and how old
// its data copy is. `import.meta.env.DEV` is false in every build, so the production
// bundle and the demo never carry it (the bundler drops the whole branch).
export function PreviewNote() {
  if (!import.meta.env.DEV) return null;
  const branch = import.meta.env.VITE_PREVIEW_BRANCH;
  if (!branch) return null;
  const data = import.meta.env.VITE_PREVIEW_DATA;
  return (
    <div
      role="note"
      title={data ? `${branch} · ${data}` : branch}
      className="pointer-events-none fixed bottom-1 left-1 z-[60] max-w-[60vw] truncate rounded bg-black/55 px-1.5 py-0.5 font-mono text-[10px] leading-tight text-white/80"
    >
      preview: {branch}
      {data ? ` · ${data}` : ""}
    </div>
  );
}
