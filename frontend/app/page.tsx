"use client";

import Link from "next/link";
import { Icon, Logo, buttonClass, type IconName } from "./components/ui";

const transcriptLines = [
  { t: "11:04", speaker: "Priya", text: "So the plan is still to ship search before the Jira sync?" },
  { t: "11:09", speaker: "Marcus", text: "Yeah — search first. Jira sync slips to next sprint, that's fine." },
  { t: "11:22", speaker: "Priya", text: "Dan, can you own the reindexing job? It's blocked on the embeddings change." },
  { t: "11:30", speaker: "Dan", text: "I can, but I need the new chunk size decided by Thursday." },
];

const outputRows: { icon: IconName; tone: string; label: string; text: string }[] = [
  {
    icon: "checkCircle",
    tone: "bg-emerald-50 text-emerald-600",
    label: "Decision",
    text: "Chunk transcripts at 200 words with 40-word overlap; revisit after first query results.",
  },
  {
    icon: "checkSquare",
    tone: "bg-indigo-50 text-indigo-600",
    label: "Action item",
    text: "Dan — reindex the transcript search job. Due Thursday.",
  },
  {
    icon: "alert",
    tone: "bg-amber-50 text-amber-600",
    label: "Risk",
    text: "Jira sync slipping a sprint may affect the Q3 integrations demo.",
  },
];

const capabilities: { icon: IconName; term: string; body: string }[] = [
  {
    icon: "checkCircle",
    term: "Decisions",
    body: "Every call made in a meeting, pulled out as a plain sentence you can scan without re-listening to the recording.",
  },
  {
    icon: "checkSquare",
    term: "Action items",
    body: "Who owns it and when it's due — extracted from how people actually spoke, not a template you fill in after.",
  },
  {
    icon: "alert",
    term: "Risks & deadlines",
    body: "Flagged as they're raised in conversation, before they've had a chance to quietly slip.",
  },
  {
    icon: "search",
    term: "Ask across meetings",
    body: "“What did we decide about the chunking size?” searches every past transcript your team has recorded, not just this one.",
  },
  {
    icon: "link",
    term: "Synced where work happens",
    body: "Action items can open as GitHub issues or Jira tickets automatically, and a summary lands in Slack.",
  },
  {
    icon: "shield",
    term: "Private to your team",
    body: "Each organization's meetings are isolated, with role-based access and an audit trail of admin actions.",
  },
];

const steps = [
  {
    title: "Record or upload",
    body: "Drop in a recording from any meeting tool. No bot has to join the call.",
  },
  {
    title: "Transcribed and read",
    body: "Speech-to-text, then a pass that pulls out decisions, owners, risks, and open questions.",
  },
  {
    title: "Filed automatically",
    body: "Action items sync to GitHub or Jira, a summary posts to Slack, and the transcript joins your searchable record.",
  },
];

export default function LandingPage() {
  return (
    <div className="bg-white text-slate-900">
      <header className="sticky top-0 z-30 border-b border-slate-200/70 bg-white/80 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <Logo />
          <div className="flex items-center gap-2">
            <Link href="/login" className={buttonClass("ghost", "sm")}>
              Sign in
            </Link>
            <Link href="/register" className={buttonClass("primary", "sm")}>
              Get started
            </Link>
          </div>
        </div>
      </header>

      <section className="relative overflow-hidden">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-[34rem] bg-[radial-gradient(60rem_28rem_at_50%_-10%,rgba(99,102,241,0.14),transparent)]"
        />
        <div className="relative mx-auto grid max-w-6xl items-center gap-14 px-6 pb-24 pt-20 lg:grid-cols-[1.05fr_1fr]">
          <div className="animate-fade-in-up">
            <span className="inline-flex items-center gap-2 rounded-full border border-indigo-100 bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
              <Icon name="sparkles" className="h-3.5 w-3.5" />
              AI meeting intelligence
            </span>
            <h1 className="mt-6 text-4xl font-semibold leading-[1.08] tracking-tight text-slate-900 sm:text-5xl">
              Meetings end. The decisions shouldn&apos;t get{" "}
              <span className="bg-gradient-to-r from-indigo-600 to-sky-500 bg-clip-text text-transparent">
                lost with them.
              </span>
            </h1>
            <p className="mt-6 max-w-xl text-lg leading-relaxed text-slate-600">
              Upload a recording and get the decisions, owned action items, and risks it produced —
              searchable across every meeting your team has ever had.
            </p>
            <div className="mt-9 flex flex-wrap items-center gap-3">
              <Link href="/login" className={buttonClass("primary")}>
                Sign in to your workspace
              </Link>
              <Link href="/register" className={buttonClass("secondary")}>
                Create an account
              </Link>
            </div>
          </div>

          <div className="animate-fade-in-up [animation-delay:120ms]">
            <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-pop">
              <div className="flex items-center gap-1.5 border-b border-slate-100 bg-slate-50 px-4 py-3">
                <span className="h-2.5 w-2.5 rounded-full bg-slate-300" />
                <span className="h-2.5 w-2.5 rounded-full bg-slate-300" />
                <span className="h-2.5 w-2.5 rounded-full bg-slate-300" />
                <span className="ml-3 text-xs font-medium text-slate-500">Sprint planning · transcript</span>
              </div>
              <div className="space-y-2 bg-slate-50/50 px-5 py-4 font-mono text-[12.5px] leading-relaxed text-slate-600">
                {transcriptLines.map((line) => (
                  <div key={line.t} className="flex gap-3">
                    <span className="shrink-0 text-slate-400">{line.t}</span>
                    <span>
                      <span className="font-semibold text-slate-800">{line.speaker}</span> {line.text}
                    </span>
                  </div>
                ))}
              </div>
              <div className="space-y-3 border-t border-slate-100 px-5 py-4">
                {outputRows.map((row) => (
                  <div key={row.label} className="flex items-start gap-3">
                    <span
                      className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${row.tone}`}
                    >
                      <Icon name={row.icon} className="h-3.5 w-3.5" />
                    </span>
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                        {row.label}
                      </p>
                      <p className="text-sm text-slate-800">{row.text}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="border-t border-slate-100 bg-slate-50/60">
        <div className="mx-auto max-w-6xl px-6 py-20">
          <h2 className="text-3xl font-semibold tracking-tight">What comes out of a meeting</h2>
          <p className="mt-3 max-w-2xl text-slate-600">
            Everything your team agreed on, in a form you can scan, search and act on.
          </p>
          <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {capabilities.map((c) => (
              <div
                key={c.term}
                className="rounded-xl border border-slate-200 bg-white p-6 shadow-card transition-shadow hover:shadow-md"
              >
                <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                  <Icon name={c.icon} className="h-5 w-5" />
                </span>
                <h3 className="mt-5 font-semibold text-slate-900">{c.term}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{c.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="border-t border-slate-100">
        <div className="mx-auto max-w-6xl px-6 py-20">
          <h2 className="text-3xl font-semibold tracking-tight">How it works</h2>
          <div className="mt-12 grid gap-10 md:grid-cols-3">
            {steps.map((step, i) => (
              <div key={step.title}>
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-slate-900 text-sm font-semibold text-white">
                  {i + 1}
                </span>
                <h3 className="mt-5 font-semibold text-slate-900">{step.title}</h3>
                <p className="mt-2 max-w-xs text-sm leading-relaxed text-slate-600">{step.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="px-6 pb-20">
        <div className="mx-auto max-w-6xl overflow-hidden rounded-3xl bg-slate-900 px-8 py-14 text-center">
          <h2 className="text-3xl font-semibold tracking-tight text-white">
            Never lose a decision again.
          </h2>
          <p className="mx-auto mt-3 max-w-lg text-slate-400">
            Upload your first recording and see the summary, owners and risks in a couple of minutes.
          </p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <Link
              href="/register"
              className="inline-flex items-center justify-center rounded-lg bg-white px-5 py-2.5 text-sm font-medium text-slate-900 transition-colors hover:bg-slate-100"
            >
              Create an account
            </Link>
            <Link
              href="/login"
              className="inline-flex items-center justify-center rounded-lg px-5 py-2.5 text-sm font-medium text-white ring-1 ring-inset ring-white/25 transition-colors hover:bg-white/10"
            >
              Sign in
            </Link>
          </div>
        </div>
      </section>

      <footer className="border-t border-slate-200">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-8 text-sm text-slate-500">
          <Logo />
          <Link href="/login" className="font-medium text-indigo-600 hover:text-indigo-700">
            Sign in
          </Link>
        </div>
      </footer>
    </div>
  );
}
