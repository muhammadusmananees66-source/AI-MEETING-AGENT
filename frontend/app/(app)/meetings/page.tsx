"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Meeting, deleteMeeting, listMeetings, uploadMeeting } from "@/lib/api";
import { formatBytes, formatDateTime, formatRelative } from "@/lib/format";
import {
  Alert,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  Icon,
  PageHeader,
  SectionTitle,
  Skeleton,
  StatusBadge,
  cx,
  inputClass,
} from "../../components/ui";

const IN_PROGRESS = new Set(["uploaded", "transcribing", "transcribed", "summarizing"]);

type Notice = { variant: "success" | "warning"; text: string };

function friendlyUploadError(err: unknown): string {
  const message = err instanceof Error ? err.message : "Upload failed.";
  if (message === "Failed to fetch") {
    return "Couldn't reach the server — it may be waking up. Wait a few seconds and check the list below before uploading again, so the same recording isn't added twice.";
  }
  return message;
}

export default function MeetingsPage() {
  const [meetings, setMeetings] = useState<Meeting[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [title, setTitle] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [notice, setNotice] = useState<Notice | null>(null);
  const [query, setQuery] = useState("");

  const [deleteTarget, setDeleteTarget] = useState<Meeting | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const meetingsRef = useRef<Meeting[]>([]);

  const refresh = useCallback(async () => {
    try {
      const data = await listMeetings();
      meetingsRef.current = data;
      setMeetings(data);
      setLoadError(null);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : "Failed to load meetings.");
    } finally {
      setLoaded(true);
    }
  }, []);

  // Poll quickly while anything is still processing, slowly otherwise. The
  // API runs on a small free-tier instance, so idle polling is kept rare.
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function tick() {
      await refresh();
      if (cancelled) return;
      const busy = meetingsRef.current.some((m) => IN_PROGRESS.has(m.status));
      timer = setTimeout(tick, busy ? 10_000 : 60_000);
    }
    tick();

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [refresh]);

  function selectFile(selected: File | null) {
    setFile(selected);
    setUploadError(null);
    if (selected && !title.trim()) {
      setTitle(selected.name.replace(/\.[^/.]+$/, ""));
    }
  }

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!file || !title.trim()) return;
    setUploading(true);
    setUploadError(null);
    setNotice(null);
    try {
      await uploadMeeting(title.trim(), file);
      setTitle("");
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      setNotice({
        variant: "success",
        text: "Upload complete. Transcription and analysis are running — this usually takes a minute or two, and the status below updates automatically.",
      });
      await refresh();
    } catch (err) {
      setUploadError(friendlyUploadError(err));
    } finally {
      setUploading(false);
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      const result = await deleteMeeting(deleteTarget.id);
      const removed = deleteTarget;
      setDeleteTarget(null);
      setMeetings((prev) => prev.filter((m) => m.id !== removed.id));
      meetingsRef.current = meetingsRef.current.filter((m) => m.id !== removed.id);
      setNotice(
        result.search_index_cleaned
          ? { variant: "success", text: `"${removed.title}" and its recording were permanently deleted.` }
          : {
              variant: "warning",
              text: `"${removed.title}" and its recording were deleted, but the search index couldn't be updated — excerpts may still appear in "Ask across meetings" until it is.`,
            }
      );
    } catch (err) {
      setDeleteError(
        err instanceof Error && err.message !== "Failed to fetch"
          ? err.message
          : "Couldn't reach the server. Nothing was deleted — please try again."
      );
    } finally {
      setDeleting(false);
    }
  }

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q ? meetings.filter((m) => m.title.toLowerCase().includes(q)) : meetings;
  }, [meetings, query]);

  return (
    <div className="animate-fade-in-up">
      <PageHeader
        title="Meetings"
        description="Upload a recording to get a transcript, summary, decisions, action items and risks."
      />

      {notice && (
        <Alert
          variant={notice.variant}
          className="mb-6"
          onDismiss={() => setNotice(null)}
        >
          {notice.text}
        </Alert>
      )}

      <Card className="mb-8">
        <form onSubmit={handleUpload} className="p-5 sm:p-6">
          <SectionTitle icon="upload">New meeting</SectionTitle>

          <div className="mt-4 grid gap-4 lg:grid-cols-[1fr_20rem]">
            <label
              htmlFor="audio-file"
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                const dropped = e.dataTransfer.files?.[0];
                if (dropped) selectFile(dropped);
              }}
              className={cx(
                "flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-8 text-center transition-colors",
                dragOver
                  ? "border-indigo-400 bg-indigo-50"
                  : file
                    ? "border-emerald-300 bg-emerald-50/50"
                    : "border-slate-300 bg-slate-50/60 hover:border-indigo-300 hover:bg-indigo-50/40"
              )}
            >
              <span
                className={cx(
                  "mb-3 flex h-11 w-11 items-center justify-center rounded-full",
                  file ? "bg-emerald-100 text-emerald-700" : "bg-white text-indigo-600 shadow-card"
                )}
              >
                <Icon name={file ? "check" : "upload"} className="h-5 w-5" />
              </span>
              {file ? (
                <>
                  <span className="max-w-full truncate text-sm font-medium text-slate-900">
                    {file.name}
                  </span>
                  <span className="mt-0.5 text-xs text-slate-500">
                    {formatBytes(file.size)} · click to choose a different file
                  </span>
                </>
              ) : (
                <>
                  <span className="text-sm font-medium text-slate-900">
                    Drop an audio file here, or <span className="text-indigo-600">browse</span>
                  </span>
                  <span className="mt-0.5 text-xs text-slate-500">
                    MP3, WAV, M4A, OGG, OPUS, FLAC, MP4 or WebM · up to 500 MB
                  </span>
                </>
              )}
              <input
                id="audio-file"
                ref={fileInputRef}
                type="file"
                accept="audio/*,video/mp4,video/webm,.mp3,.wav,.m4a,.mp4,.ogg,.oga,.opus,.webm,.flac"
                className="sr-only"
                onChange={(e) => selectFile(e.target.files?.[0] ?? null)}
              />
            </label>

            <div className="flex flex-col justify-between gap-4">
              <div>
                <label htmlFor="meeting-title" className="mb-1.5 block text-sm font-medium text-slate-700">
                  Title
                </label>
                <input
                  id="meeting-title"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  required
                  maxLength={500}
                  placeholder="Sprint planning"
                  className={inputClass}
                />
              </div>
              <Button type="submit" loading={uploading} disabled={!file || !title.trim()}>
                {uploading ? "Uploading…" : "Upload & analyze"}
              </Button>
            </div>
          </div>

          {uploadError && (
            <Alert variant="error" className="mt-4">
              {uploadError}
            </Alert>
          )}
        </form>
      </Card>

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <SectionTitle count={loaded ? meetings.length : undefined}>All meetings</SectionTitle>
        <div className="relative w-full sm:w-72">
          <Icon
            name="search"
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
          />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by title"
            aria-label="Search meetings by title"
            className={cx(inputClass, "py-2 pl-9")}
          />
        </div>
      </div>

      {loadError && (
        <Alert variant="error" title="Couldn't load your meetings" className="mb-4">
          <span>{loadError}</span>{" "}
          <button type="button" onClick={refresh} className="font-medium underline">
            Retry
          </button>
        </Alert>
      )}

      <Card className="overflow-hidden">
        {!loaded ? (
          <ul className="divide-y divide-slate-100">
            {[0, 1, 2].map((i) => (
              <li key={i} className="flex items-center gap-4 px-5 py-4">
                <div className="flex-1 space-y-2">
                  <Skeleton className="h-4 w-1/3" />
                  <Skeleton className="h-3 w-1/5" />
                </div>
                <Skeleton className="h-6 w-24 rounded-full" />
              </li>
            ))}
          </ul>
        ) : filtered.length === 0 ? (
          meetings.length === 0 ? (
            <EmptyState
              icon="mic"
              title="No meetings yet"
              description="Upload your first recording above to see its transcript, summary and action items here."
            />
          ) : (
            <EmptyState icon="search" title="No meetings match your search" />
          )
        ) : (
          <ul className="divide-y divide-slate-100">
            {filtered.map((m) => (
              <li
                key={m.id}
                className="group flex items-center gap-3 px-5 py-4 transition-colors hover:bg-slate-50/80"
              >
                <Link href={`/meetings/${m.id}`} className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-900 group-hover:text-indigo-700">
                    {m.title}
                  </p>
                  <p className="mt-0.5 text-xs text-slate-500" title={formatDateTime(m.created_at)}>
                    {formatRelative(m.created_at)}
                    {m.created_at && <span className="hidden sm:inline"> · {formatDateTime(m.created_at)}</span>}
                  </p>
                </Link>
                <StatusBadge status={m.status} />
                <button
                  type="button"
                  onClick={() => {
                    setDeleteError(null);
                    setDeleteTarget(m);
                  }}
                  aria-label={`Delete ${m.title}`}
                  title="Delete permanently"
                  className="rounded-lg p-2 text-slate-400 transition-colors hover:bg-red-50 hover:text-red-600"
                >
                  <Icon name="trash" className="h-4 w-4" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete this meeting permanently?"
        description={
          <>
            <span className="font-medium text-slate-700">&ldquo;{deleteTarget?.title}&rdquo;</span>{" "}
            — the audio recording, transcript, summary and analysis will be erased and the storage
            space freed. This cannot be undone.
          </>
        }
        confirmLabel="Delete permanently"
        busy={deleting}
        error={deleteError}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!deleting) setDeleteTarget(null);
        }}
      />
    </div>
  );
}
