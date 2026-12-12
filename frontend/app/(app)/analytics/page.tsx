"use client";

import { useEffect, useState } from "react";
import { AnalyticsOverview, getAnalyticsOverview } from "@/lib/api";
import {
  Alert,
  Card,
  Icon,
  PageHeader,
  SectionTitle,
  Skeleton,
  cx,
  inputClass,
  type IconName,
} from "../../components/ui";

const STATUS_BARS: Record<string, string> = {
  completed: "bg-emerald-500",
  failed: "bg-red-500",
  uploaded: "bg-slate-400",
  transcribing: "bg-blue-500",
  transcribed: "bg-blue-500",
  summarizing: "bg-amber-500",
};

const SENTIMENT_PILLS: Record<string, string> = {
  positive: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  neutral: "bg-slate-100 text-slate-700 ring-slate-200",
  negative: "bg-red-50 text-red-700 ring-red-200",
  mixed: "bg-amber-50 text-amber-800 ring-amber-200",
};

export default function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [days, setDays] = useState(90);

  useEffect(() => {
    setData(null);
    setError(null);
    getAnalyticsOverview(days)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load analytics."));
  }, [days]);

  const header = (
    <PageHeader
      title="Analytics"
      description="Meeting volume, outcomes and recurring themes across your workspace."
      actions={
        <select
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          aria-label="Time range"
          className={cx(inputClass, "w-auto py-2 pr-9")}
        >
          <option value={30}>Last 30 days</option>
          <option value={90}>Last 90 days</option>
          <option value={365}>Last year</option>
        </select>
      }
    />
  );

  if (error) {
    return (
      <div className="animate-fade-in-up">
        {header}
        <Alert variant="error" title="Couldn't load analytics">
          {error}
        </Alert>
      </div>
    );
  }
  if (!data) {
    return (
      <div>
        {header}
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-28 rounded-xl" />
          ))}
        </div>
        <Skeleton className="mt-6 h-64 rounded-xl" />
      </div>
    );
  }

  const weeks = Object.entries(data.meeting_frequency_by_week);
  const maxWeekCount = Math.max(1, ...Object.values(data.meeting_frequency_by_week));
  const totalStatusCount = Math.max(
    1,
    Object.values(data.meetings_by_status).reduce((a, b) => a + b, 0)
  );

  return (
    <div className="animate-fade-in-up space-y-6">
      {header}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard icon="mic" label="Total meetings" value={data.total_meetings} />
        <StatCard icon="checkCircle" label="Completed" value={data.completed_meetings} />
        <StatCard icon="sparkles" label="Decisions made" value={data.total_decisions} />
        <StatCard icon="checkSquare" label="Action items" value={data.total_action_items} />
      </div>

      <Card className="p-6">
        <SectionTitle icon="barChart">Meetings per week</SectionTitle>
        <div className="mt-5 space-y-2.5">
          {weeks.map(([week, count]) => (
            <div key={week} className="flex items-center gap-3 text-xs">
              <span className="w-24 shrink-0 font-mono text-slate-500">{week}</span>
              <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-slate-100">
                <div
                  className="h-full rounded-full bg-indigo-500"
                  style={{ width: `${(count / maxWeekCount) * 100}%` }}
                />
              </div>
              <span className="w-6 text-right font-medium text-slate-700">{count}</span>
            </div>
          ))}
          {weeks.length === 0 && (
            <p className="text-sm text-slate-500">No meetings in this period.</p>
          )}
        </div>
      </Card>

      <div className="grid gap-6 md:grid-cols-2">
        <Card className="p-6">
          <SectionTitle>Meetings by status</SectionTitle>
          <div className="mt-5 space-y-3">
            {Object.entries(data.meetings_by_status).map(([status, count]) => (
              <div key={status} className="flex items-center gap-3 text-xs">
                <span className="w-24 shrink-0 capitalize text-slate-600">{status}</span>
                <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100">
                  <div
                    className={cx("h-full rounded-full", STATUS_BARS[status] ?? "bg-slate-400")}
                    style={{ width: `${(count / totalStatusCount) * 100}%` }}
                  />
                </div>
                <span className="w-6 text-right font-medium text-slate-700">{count}</span>
              </div>
            ))}
            {Object.keys(data.meetings_by_status).length === 0 && (
              <p className="text-sm text-slate-500">No meetings in this period.</p>
            )}
          </div>
        </Card>

        <Card className="p-6">
          <SectionTitle>Sentiment</SectionTitle>
          <div className="mt-5 flex flex-wrap gap-2">
            {Object.entries(data.sentiment_breakdown).map(([sentiment, count]) => (
              <span
                key={sentiment}
                className={cx(
                  "inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-sm font-medium capitalize ring-1 ring-inset",
                  SENTIMENT_PILLS[sentiment.toLowerCase()] ?? SENTIMENT_PILLS.neutral
                )}
              >
                {sentiment}
                <span className="rounded-full bg-white/70 px-1.5 text-xs">{count}</span>
              </span>
            ))}
            {Object.keys(data.sentiment_breakdown).length === 0 && (
              <p className="text-sm text-slate-500">No completed meetings yet.</p>
            )}
          </div>
        </Card>
      </div>

      {data.recurring_risks.length > 0 && (
        <Card className="p-6">
          <SectionTitle icon="alert" count={data.recurring_risks.length}>
            Recurring risks
          </SectionTitle>
          <ul className="mt-4 space-y-2.5">
            {data.recurring_risks.map((risk, idx) => (
              <li key={idx} className="flex gap-2.5 text-sm text-slate-700">
                <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-amber-500" />
                {risk}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {data.not_yet_available.length > 0 && (
        <p className="text-xs text-slate-400">
          Not yet tracked: {data.not_yet_available.join(", ")}
        </p>
      )}
    </div>
  );
}

function StatCard({ icon, label, value }: { icon: IconName; label: string; value: number }) {
  return (
    <Card className="p-5">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-slate-500">{label}</span>
        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
          <Icon name={icon} className="h-4 w-4" />
        </span>
      </div>
      <div className="mt-3 text-3xl font-semibold tracking-tight text-slate-900">{value}</div>
    </Card>
  );
}
