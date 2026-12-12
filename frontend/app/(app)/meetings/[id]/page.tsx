"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  MeetingDetail,
  deleteMeeting,
  getMeeting,
  reprocessMeeting,
  syncGithubIssues,
  syncJiraIssues,
} from "@/lib/api";
import { formatDateTime, formatTimestamp } from "@/lib/format";
import {
  Alert,
  Button,
  Card,
  ConfirmDialog,
  Icon,
  SectionTitle,
  Skeleton,
  StatusBadge,
  cx,
  inputClass,
  type IconName,
} from "../../../components/ui";

const PIPELINE_STEPS = ["Uploaded", "Transcribing", "Analyzing", "Complete"];

function pipelineIndex(status: string): number {
  switch (status) {
    case "uploaded":
      return 0;
    case "transcribing":
      return 1;
    case "transcribed":
    case "summarizing":
      return 2;
    case "completed":
      return 3;
    default:
      return 0;
  }
}

const SENTIMENT_STYLES: Record<string, string> = {
  positive: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  neutral: "bg-slate-100 text-slate-700 ring-slate-200",
  negative: "bg-red-50 text-red-700 ring-red-200",
  mixed: "bg-amber-50 text-amber-800 ring-amber-200",
};

export default function MeetingDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [meeting, setMeeting] = useState<MeetingDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [githubRepo, setGithubRepo] = useState("");
  const [githubSyncing, setGithubSyncing] = useState(false);
  const [githubSyncError, setGithubSyncError] = useState<string | null>(null);
  const [githubSyncedCount, setGithubSyncedCount] = useState<number | null>(null);

  const [jiraProjectKey, setJiraProjectKey] = useState("");
  const [jiraSyncing, setJiraSyncing] = useState(false);
  const [jiraSyncError, setJiraSyncError] = useState<string | null>(null);
  const [jiraSyncedCount, setJiraSyncedCount] = useState<number | null>(null);

  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const [rerunning, setRerunning] = useState(false);
  const [rerunError, setRerunError] = useState<string | null>(null);
  // Bumping this restarts the load/poll effect after a re-run is started.
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function load() {
      try {
        const data = await getMeeting(params.id);
        if (cancelled) return;
        setMeeting(data);
        setError(null);
        if (data.status !== "completed" && data.status !== "failed") {
          timer = setTimeout(load, 8000);
        }
      } catch (err) {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Failed to load meeting.");
      }
    }
    load();

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [params.id, reloadKey]);

  async function handleRerun() {
    setRerunning(true);
    setRerunError(null);
    try {
      const updated = await reprocessMeeting(params.id);
      setMeeting((prev) => (prev ? { ...prev, status: updated.status, failure_reason: null } : prev));
      setReloadKey((k) => k + 1);
    } catch (err) {
      setRerunError(
        err instanceof Error && err.message !== "Failed to fetch"
          ? err.message
          : "Couldn't reach the server. Please try again in a few seconds."
      );
    } finally {
      setRerunning(false);
    }
  }

  async function handleGithubSync() {
    setGithubSyncing(true);
    setGithubSyncError(null);
    setGithubSyncedCount(null);
    try {
      const result = await syncGithubIssues(params.id, githubRepo || undefined);
      setGithubSyncedCount(result.created.length);
      setMeeting(await getMeeting(params.id));
    } catch (err) {
      setGithubSyncError(err instanceof Error ? err.message : "GitHub sync failed.");
    } finally {
      setGithubSyncing(false);
    }
  }

  async function handleJiraSync() {
    setJiraSyncing(true);
    setJiraSyncError(null);
    setJiraSyncedCount(null);
    try {
      const result = await syncJiraIssues(params.id, jiraProjectKey || undefined);
      setJiraSyncedCount(result.created.length);
      setMeeting(await getMeeting(params.id));
    } catch (err) {
      setJiraSyncError(err instanceof Error ? err.message : "Jira sync failed.");
    } finally {
      setJiraSyncing(false);
    }
  }

  async function handleConfirmDelete() {
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteMeeting(params.id);
      router.push("/meetings");
    } catch (err) {
      setDeleteError(
        err instanceof Error && err.message !== "Failed to fetch"
          ? err.message
          : "Couldn't reach the server. Nothing was deleted — please try again."
      );
      setDeleting(false);
    }
  }

  if (error && !meeting) {
    return (
      <div className="mx-auto max-w-xl">
        <BackLink />
        <Alert variant="error" title="Couldn't load this meeting">
          {error}
        </Alert>
      </div>
    );
  }
  if (!meeting) return <DetailSkeleton />;

  const intel = meeting.intelligence;
  const githubIssues = intel?.github_issues ?? [];
  const jiraIssues = intel?.jira_issues ?? [];
  const agentErrors = intel?.agent_errors ?? [];
  const actionItems = intel?.action_items ?? [];
  const segments = meeting.transcript_segments ?? [];
  const speakerCount = new Set(segments.map((s) => s.speaker)).size;
  const inProgress = meeting.status !== "completed" && meeting.status !== "failed";
  const canRerun =
    Boolean(meeting.transcript_text?.trim()) && (meeting.status === "completed" || meeting.status === "failed");
  const hasAnyAnalysis =
    Boolean(meeting.executive_summary) ||
    (intel &&
      (intel.decisions.length > 0 ||
        intel.risks.length > 0 ||
        intel.deadlines.length > 0 ||
        intel.open_questions.length > 0 ||
        actionItems.length > 0));

  return (
    <div className="animate-fade-in-up space-y-6">
      <div>
        <BackLink />
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="truncate text-2xl font-semibold tracking-tight text-slate-900">
              {meeting.title}
            </h1>
            <div className="mt-2 flex flex-wrap items-center gap-3 text-sm text-slate-500">
              <StatusBadge status={meeting.status} />
              {meeting.created_at && <span>{formatDateTime(meeting.created_at)}</span>}
              {intel?.sentiment && (
                <span
                  className={cx(
                    "rounded-full px-2.5 py-1 text-xs font-medium capitalize ring-1 ring-inset",
                    SENTIMENT_STYLES[intel.sentiment.toLowerCase()] ?? SENTIMENT_STYLES.neutral
                  )}
                >
                  {intel.sentiment} tone
                </span>
              )}
            </div>
          </div>
          <div className="flex items-center gap-2">
            {canRerun && (
              <Button variant="secondary" size="sm" onClick={handleRerun} loading={rerunning}>
                <Icon name="sparkles" className="h-4 w-4" />
                Re-run analysis
              </Button>
            )}
            <Button
              variant="danger"
              size="sm"
              onClick={() => {
                setDeleteError(null);
                setConfirmingDelete(true);
              }}
            >
              <Icon name="trash" className="h-4 w-4" />
              Delete
            </Button>
          </div>
        </div>
      </div>

      {rerunError && <Alert variant="error">{rerunError}</Alert>}

      {inProgress && (
        <Card className="p-5">
          <ol className="grid grid-cols-4 gap-2">
            {PIPELINE_STEPS.map((label, i) => {
              const current = pipelineIndex(meeting.status);
              const done = i < current;
              const active = i === current;
              return (
                <li key={label}>
                  <div
                    className={cx(
                      "h-1.5 rounded-full",
                      done ? "bg-indigo-600" : active ? "animate-pulse bg-indigo-400" : "bg-slate-200"
                    )}
                  />
                  <p
                    className={cx(
                      "mt-2 text-xs font-medium",
                      done || active ? "text-slate-900" : "text-slate-400"
                    )}
                  >
                    {label}
                  </p>
                </li>
              );
            })}
          </ol>
          <p className="mt-3 text-xs text-slate-500">
            This page updates automatically. Processing usually takes a minute or two.
          </p>
        </Card>
      )}

      {meeting.status === "failed" && (
        <Alert variant="error" title="Processing failed">
          {meeting.failure_reason || "No further detail was recorded."}
        </Alert>
      )}

      {meeting.status === "completed" && agentErrors.length > 0 && (
        <Alert variant="warning" title="Some AI analysis steps failed, so parts of this page may be empty">
          <ul className="mt-1 list-inside list-disc space-y-0.5">
            {agentErrors.map((e, idx) => (
              <li key={idx}>
                <span className="font-medium">{e.agent}:</span> {e.error}
              </li>
            ))}
          </ul>
        </Alert>
      )}

      {meeting.status === "completed" && !intel && (
        <Alert variant="warning" title="The detailed analysis is missing for this meeting">
          Only the transcript was saved. Use <span className="font-medium">Re-run analysis</span> above
          to generate the summary, decisions, action items and risks from the saved transcript.
        </Alert>
      )}

      {meeting.status === "completed" && !hasAnyAnalysis && agentErrors.length === 0 && (
        <Alert variant="info" title="No analysis was produced for this meeting">
          The transcript is below, but no summary, decisions or action items were extracted.
        </Alert>
      )}

      {meeting.executive_summary && (
        <Card className="border-l-4 border-l-indigo-500 p-6">
          <SectionTitle icon="sparkles">Executive summary</SectionTitle>
          <p className="mt-3 whitespace-pre-wrap text-[15px] leading-relaxed text-slate-700">
            {meeting.executive_summary}
          </p>
        </Card>
      )}

      {intel && (
        <div className="grid gap-4 md:grid-cols-2">
          <InsightCard icon="checkCircle" tone="emerald" title="Decisions" items={intel.decisions} showEmpty={meeting.status === "completed"} />
          <InsightCard icon="alert" tone="amber" title="Risks" items={intel.risks} showEmpty={meeting.status === "completed"} />
          <InsightCard icon="clock" tone="sky" title="Deadlines" items={intel.deadlines} showEmpty={meeting.status === "completed"} />
          <InsightCard icon="help" tone="violet" title="Open questions" items={intel.open_questions} showEmpty={meeting.status === "completed"} />
        </div>
      )}

      {actionItems.length > 0 && (
        <Card>
          <div className="border-b border-slate-100 px-6 py-4">
            <SectionTitle icon="checkSquare" count={actionItems.length}>
              Action items
            </SectionTitle>
          </div>
          <ul className="divide-y divide-slate-100">
            {actionItems.map((item, idx) => {
              const linkedGithubIssue = githubIssues.find((gi) => gi.action_item_index === idx);
              const linkedJiraIssue = jiraIssues.find((ji) => ji.action_item_index === idx);
              return (
                <li key={idx} className="flex gap-4 px-6 py-4">
                  <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded border border-slate-300 text-transparent">
                    <Icon name="check" className="h-3 w-3" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm text-slate-900">{item.description}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                      <Chip>Owner: {item.owner ?? "unassigned"}</Chip>
                      <Chip>Due: {item.due_date ?? "not stated"}</Chip>
                      {linkedGithubIssue && (
                        <a
                          href={linkedGithubIssue.issue_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-full bg-slate-900 px-2.5 py-1 font-medium text-white hover:bg-slate-700"
                        >
                          <Icon name="github" className="h-3 w-3" />#{linkedGithubIssue.issue_number}
                        </a>
                      )}
                      {linkedJiraIssue && (
                        <a
                          href={linkedJiraIssue.issue_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-full bg-blue-600 px-2.5 py-1 font-medium text-white hover:bg-blue-700"
                        >
                          <Icon name="link" className="h-3 w-3" />
                          {linkedJiraIssue.issue_key}
                        </a>
                      )}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>

          <div className="space-y-3 border-t border-slate-100 bg-slate-50/60 px-6 py-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Sync action items
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <input
                value={githubRepo}
                onChange={(e) => setGithubRepo(e.target.value)}
                placeholder="owner/repo (optional if a default is configured)"
                aria-label="GitHub repository"
                className={cx(inputClass, "max-w-sm py-2")}
              />
              <Button variant="secondary" size="sm" loading={githubSyncing} onClick={handleGithubSync}>
                <Icon name="github" className="h-4 w-4" />
                Sync to GitHub
              </Button>
              {githubSyncedCount !== null && (
                <span className="text-xs font-medium text-emerald-700">
                  Created {githubSyncedCount} new issue(s).
                </span>
              )}
            </div>
            {githubSyncError && <p className="text-sm text-red-600">{githubSyncError}</p>}

            <div className="flex flex-wrap items-center gap-2">
              <input
                value={jiraProjectKey}
                onChange={(e) => setJiraProjectKey(e.target.value)}
                placeholder="PROJECT_KEY (optional if a default is configured)"
                aria-label="Jira project key"
                className={cx(inputClass, "max-w-sm py-2")}
              />
              <Button variant="secondary" size="sm" loading={jiraSyncing} onClick={handleJiraSync}>
                <Icon name="link" className="h-4 w-4" />
                Sync to Jira
              </Button>
              {jiraSyncedCount !== null && (
                <span className="text-xs font-medium text-emerald-700">
                  Created {jiraSyncedCount} new issue(s).
                </span>
              )}
            </div>
            {jiraSyncError && <p className="text-sm text-red-600">{jiraSyncError}</p>}
          </div>
        </Card>
      )}

      {segments.length > 0 && (
        <Card>
          <div className="border-b border-slate-100 px-6 py-4">
            <SectionTitle icon="fileText" count={segments.length}>
              Transcript
            </SectionTitle>
          </div>
          <div className="max-h-[28rem] space-y-3 overflow-y-auto px-6 py-5">
            {segments.map((seg, idx) => (
              <div key={idx} className="flex gap-4 text-sm">
                <span className="w-12 shrink-0 pt-0.5 font-mono text-xs text-slate-400">
                  {formatTimestamp(seg.start)}
                </span>
                <p className="min-w-0 flex-1 leading-relaxed text-slate-700">
                  {speakerCount > 1 && (
                    <span className="mr-2 font-semibold text-slate-900">{seg.speaker}</span>
                  )}
                  {seg.text}
                </p>
              </div>
            ))}
          </div>
        </Card>
      )}

      <ConfirmDialog
        open={confirmingDelete}
        title="Delete this meeting permanently?"
        description={
          <>
            <span className="font-medium text-slate-700">&ldquo;{meeting.title}&rdquo;</span> — the
            audio recording, transcript, summary and analysis will be erased and the storage space
            freed. This cannot be undone.
          </>
        }
        confirmLabel="Delete permanently"
        busy={deleting}
        error={deleteError}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!deleting) setConfirmingDelete(false);
        }}
      />
    </div>
  );
}

function BackLink() {
  return (
    <Link
      href="/meetings"
      className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-slate-900"
    >
      <Icon name="arrowLeft" className="h-4 w-4" />
      All meetings
    </Link>
  );
}

function Chip({ children }: { children: React.ReactNode }) {
  return (
    <span className="rounded-full bg-slate-100 px-2.5 py-1 font-medium text-slate-600">
      {children}
    </span>
  );
}

const TONES = {
  emerald: "bg-emerald-50 text-emerald-600",
  amber: "bg-amber-50 text-amber-600",
  sky: "bg-sky-50 text-sky-600",
  violet: "bg-violet-50 text-violet-600",
} as const;

function InsightCard({
  icon,
  tone,
  title,
  items,
  showEmpty = false,
}: {
  icon: IconName;
  tone: keyof typeof TONES;
  title: string;
  items: string[];
  showEmpty?: boolean;
}) {
  if (!items || items.length === 0) {
    if (!showEmpty) return null;
    return (
      <Card className="p-5">
        <div className="flex items-center gap-3">
          <span className={cx("flex h-8 w-8 items-center justify-center rounded-lg opacity-60", TONES[tone])}>
            <Icon name={icon} className="h-4 w-4" />
          </span>
          <SectionTitle>{title}</SectionTitle>
        </div>
        <p className="mt-4 text-sm text-slate-500">
          None were stated in this recording.
        </p>
      </Card>
    );
  }
  return (
    <Card className="p-5">
      <div className="flex items-center gap-3">
        <span className={cx("flex h-8 w-8 items-center justify-center rounded-lg", TONES[tone])}>
          <Icon name={icon} className="h-4 w-4" />
        </span>
        <SectionTitle count={items.length}>{title}</SectionTitle>
      </div>
      <ul className="mt-4 space-y-2.5">
        {items.map((item, idx) => (
          <li key={idx} className="flex gap-2.5 text-sm leading-relaxed text-slate-700">
            <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-slate-400" />
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function DetailSkeleton() {
  return (
    <div className="space-y-6">
      <Skeleton className="h-4 w-24" />
      <div className="space-y-3">
        <Skeleton className="h-8 w-1/2" />
        <Skeleton className="h-6 w-40 rounded-full" />
      </div>
      <Skeleton className="h-40 w-full rounded-xl" />
      <div className="grid gap-4 md:grid-cols-2">
        <Skeleton className="h-36 rounded-xl" />
        <Skeleton className="h-36 rounded-xl" />
      </div>
    </div>
  );
}
