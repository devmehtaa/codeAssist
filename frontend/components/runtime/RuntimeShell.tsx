import Link from "next/link";

export function RuntimeShell({
  children,
  projectId,
  title,
}: {
  children: React.ReactNode;
  projectId?: string;
  title: string;
}) {
  const projectQuery = projectId ? `?projectId=${encodeURIComponent(projectId)}` : "";

  return (
    <main className="min-h-screen bg-[#eef1f5] text-ink">
      <header className="border-b border-line bg-ink px-5 py-4 text-white">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div>
            <h1 className="text-xl font-semibold">{title}</h1>
            <p className="mt-1 text-sm text-slate-300">Runtime telemetry, container health, and incidents</p>
          </div>
          <nav className="flex flex-wrap gap-2 text-sm">
            <Link className="rounded bg-white/10 px-3 py-2 text-slate-100 hover:bg-white/15" href="/runtime/projects">
              Projects
            </Link>
            <Link className="rounded bg-white/10 px-3 py-2 text-slate-100 hover:bg-white/15" href={`/runtime/services${projectQuery}`}>
              Services
            </Link>
            <Link className="rounded bg-white/10 px-3 py-2 text-slate-100 hover:bg-white/15" href={`/runtime/incidents${projectQuery}`}>
              Incidents
            </Link>
            <Link className="rounded bg-white/10 px-3 py-2 text-slate-100 hover:bg-white/15" href={`/runtime/auto-correction${projectQuery}`}>
              Auto-Correction
            </Link>
            <Link className="rounded bg-white/10 px-3 py-2 text-slate-100 hover:bg-white/15" href="/">
              Source Mode
            </Link>
          </nav>
        </div>
      </header>
      <section className="mx-auto max-w-6xl px-5 py-5">{children}</section>
    </main>
  );
}
