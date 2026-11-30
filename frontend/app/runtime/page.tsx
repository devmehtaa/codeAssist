import Link from "next/link";
import { RuntimeShell } from "@/components/runtime/RuntimeShell";

export default function RuntimeHomePage() {
  return (
    <RuntimeShell title="Runtime Mode">
      <div className="rounded-lg border border-line bg-white p-5 shadow-soft">
        <h2 className="text-lg font-semibold">Runtime Operations</h2>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
          Monitor Docker agents, detected services, container health, recent logs, and incidents.
        </p>
        <Link className="mt-4 inline-flex rounded bg-accent px-4 py-2 text-sm font-semibold text-white" href="/runtime/projects">
          Open Projects
        </Link>
      </div>
    </RuntimeShell>
  );
}
