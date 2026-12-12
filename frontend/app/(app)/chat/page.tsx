"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { askChat } from "@/lib/api";
import { Alert, Card, Icon, PageHeader, Spinner, cx, inputClass } from "../../components/ui";

type ChatTurn = {
  question: string;
  answer: string;
  sources: { meeting_id: string; meeting_title: string; excerpt: string }[];
};

const SUGGESTIONS = [
  "What decisions were made across my meetings?",
  "List all open action items and who owns them",
  "Which risks have been raised more than once?",
];

export default function ChatPage() {
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState<ChatTurn[]>([]);
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [history, pendingQuestion]);

  async function ask(text: string) {
    const trimmed = text.trim();
    if (!trimmed || pendingQuestion) return;
    setPendingQuestion(trimmed);
    setError(null);
    setQuestion("");
    try {
      const result = await askChat(trimmed);
      setHistory((prev) => [...prev, { question: trimmed, ...result }]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to get an answer.");
      setQuestion(trimmed); // keep what they typed so they can retry
    } finally {
      setPendingQuestion(null);
    }
  }

  const empty = history.length === 0 && !pendingQuestion;

  return (
    <div className="mx-auto flex max-w-3xl animate-fade-in-up flex-col">
      <PageHeader
        title="Ask across meetings"
        description="Ask a question in plain language. Answers come only from transcripts of your processed meetings, with the sources cited."
      />

      <div className="min-h-[18rem] space-y-6 pb-6">
        {empty && (
          <Card className="p-8 text-center">
            <span className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-indigo-50 text-indigo-600">
              <Icon name="sparkles" className="h-6 w-6" />
            </span>
            <p className="text-sm font-semibold text-slate-900">What would you like to know?</p>
            <p className="mx-auto mt-1 max-w-sm text-sm text-slate-500">
              Try one of these, or ask your own question below.
            </p>
            <div className="mt-6 flex flex-wrap justify-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => ask(s)}
                  className="rounded-full border border-slate-200 bg-white px-4 py-2 text-[13px] font-medium text-slate-700 shadow-card transition-colors hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
                >
                  {s}
                </button>
              ))}
            </div>
          </Card>
        )}

        {history.map((turn, idx) => (
          <div key={idx} className="space-y-3 animate-fade-in-up">
            <div className="flex justify-end">
              <p className="max-w-[85%] rounded-2xl rounded-br-md bg-indigo-600 px-4 py-2.5 text-sm text-white shadow-sm">
                {turn.question}
              </p>
            </div>
            <Card className="p-5">
              <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                <Icon name="sparkles" className="h-3.5 w-3.5 text-indigo-500" />
                Answer
              </div>
              <p className="whitespace-pre-wrap text-[15px] leading-relaxed text-slate-800">
                {turn.answer}
              </p>
              {turn.sources.length > 0 && (
                <div className="mt-5 border-t border-slate-100 pt-4">
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                    Sources
                  </p>
                  <ul className="space-y-2">
                    {turn.sources.map((s, sIdx) => (
                      <li key={sIdx} className="rounded-lg bg-slate-50 px-3 py-2.5">
                        <Link
                          href={`/meetings/${s.meeting_id}`}
                          className="text-[13px] font-medium text-indigo-700 hover:underline"
                        >
                          {s.meeting_title}
                        </Link>
                        <p className="mt-0.5 line-clamp-2 text-xs text-slate-500">
                          &ldquo;{s.excerpt}&hellip;&rdquo;
                        </p>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </Card>
          </div>
        ))}

        {pendingQuestion && (
          <div className="space-y-3 animate-fade-in">
            <div className="flex justify-end">
              <p className="max-w-[85%] rounded-2xl rounded-br-md bg-indigo-600 px-4 py-2.5 text-sm text-white shadow-sm">
                {pendingQuestion}
              </p>
            </div>
            <Card className="flex items-center gap-3 p-5 text-sm text-slate-500">
              <Spinner className="text-indigo-500" />
              Searching your meetings…
            </Card>
          </div>
        )}

        {error && <Alert variant="error">{error}</Alert>}
        <div ref={bottomRef} />
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask(question);
        }}
        className="sticky bottom-4 flex gap-2 rounded-2xl border border-slate-200 bg-white p-2 shadow-pop"
      >
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="What was decided about the launch date?"
          aria-label="Your question"
          className={cx(inputClass, "border-0 shadow-none focus:ring-0")}
        />
        <button
          type="submit"
          disabled={!question.trim() || pendingQuestion !== null}
          aria-label="Ask"
          className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-indigo-600 px-4 text-sm font-medium text-white transition-colors hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <span className="hidden sm:inline">Ask</span>
          <Icon name="send" className="h-4 w-4" />
        </button>
      </form>
    </div>
  );
}
