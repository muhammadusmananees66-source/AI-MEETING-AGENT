import type { ReactNode } from "react";
import { Icon, Logo, type IconName } from "./ui";

const HIGHLIGHTS: { icon: IconName; title: string; body: string }[] = [
  {
    icon: "checkCircle",
    title: "Decisions, captured",
    body: "Every call made in a meeting, pulled out as a plain sentence.",
  },
  {
    icon: "checkSquare",
    title: "Action items with owners",
    body: "Who owns what and when it is due, straight from the conversation.",
  },
  {
    icon: "search",
    title: "Searchable across meetings",
    body: "Ask a question and get an answer cited from your own transcripts.",
  },
];

// Two-column auth layout: brand panel (hidden on small screens) + form.
export default function AuthShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden overflow-hidden bg-slate-900 lg:flex lg:flex-col lg:justify-between lg:p-12">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -left-24 -top-24 h-96 w-96 rounded-full bg-indigo-600/30 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-32 right-0 h-96 w-96 rounded-full bg-sky-500/20 blur-3xl"
        />
        <div className="relative">
          <Logo light />
        </div>
        <div className="relative max-w-md">
          <h2 className="text-3xl font-semibold leading-tight tracking-tight text-white">
            Meetings end. The decisions shouldn&apos;t get lost with them.
          </h2>
          <ul className="mt-10 space-y-6">
            {HIGHLIGHTS.map((item) => (
              <li key={item.title} className="flex gap-4">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-white/10 text-indigo-300 ring-1 ring-inset ring-white/10">
                  <Icon name={item.icon} className="h-[18px] w-[18px]" />
                </span>
                <div>
                  <p className="text-sm font-medium text-white">{item.title}</p>
                  <p className="mt-0.5 text-sm text-slate-400">{item.body}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs text-slate-500">
          Transcription, analysis and search for your team&apos;s recorded meetings.
        </p>
      </aside>

      <main className="flex items-center justify-center bg-white px-6 py-12">
        <div className="w-full max-w-sm animate-fade-in-up">
          <div className="mb-10 lg:hidden">
            <Logo />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
          <p className="mt-1.5 text-sm text-slate-500">{subtitle}</p>
          <div className="mt-8">{children}</div>
        </div>
      </main>
    </div>
  );
}
