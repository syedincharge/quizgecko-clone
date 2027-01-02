import { useState } from "react";
import { Link } from "react-router-dom";
import {
  useMutation,
  useQueries,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { api, ApiError } from "../lib/api";
import { Card, ErrorNote, Spinner } from "../components/ui";
import { Mascot } from "../components/Mascot";
import { cn } from "../lib/format";

type Step = {
  label: string;
  done: boolean;
  to: string;
  icon: string;
};

function Track({ steps }: { steps: Step[] }) {
  return (
    <ol className="flex items-start gap-1 overflow-x-auto pb-1">
      {steps.map((step, index) => (
        <li key={step.label} className="flex min-w-0 items-start gap-1">
          <Link
            to={step.to}
            className="group flex w-[112px] shrink-0 flex-col items-center gap-2"
          >
            <span
              className={cn(
                "grid size-12 place-items-center rounded-2xl border",
                "transition group-hover:scale-105",
                step.done
                  ? "border-transparent bg-brand-200 text-ink-900"
                  : "border-ink-300 bg-ink-50/60 text-ink-500",
              )}
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.7"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="size-6"
                aria-hidden="true"
              >
                <path d={step.icon} />
              </svg>
            </span>
            <span
              className={cn(
                "text-center text-[13px] font-medium",
                step.done ? "text-ink-800" : "text-ink-500",
              )}
            >
              {step.done && <span className="text-mint-500">{"✓ "}</span>}
              {step.label}
            </span>
          </Link>
          {index < steps.length - 1 && (
            <span
              className={cn(
                "mt-6 hidden h-0.5 w-10 rounded-full sm:block",
                step.done ? "bg-brand-400/70" : "bg-ink-300",
              )}
              aria-hidden="true"
            />
          )}
        </li>
      ))}
    </ol>
  );
}

export function Overview() {
  const client = useQueryClient();
  const [editing, setEditing] = useState<string | null>(null);

  const workspace = useQuery({
    queryKey: ["workspace"],
    queryFn: api.currentWorkspace,
  });

  const rename = useMutation({
    mutationFn: (name: string) => api.renameWorkspace(name),
    onSuccess: (updated) => {
      client.setQueryData(["workspace"], updated);
      setEditing(null);
    },
  });
  const sources = useQuery({ queryKey: ["sources"], queryFn: api.listSources });
  const [quiz, mindMap] = useQueries({
    queries: [
      { queryKey: ["quiz"], queryFn: () => ifMade(api.quiz) },
      { queryKey: ["mind-map"], queryFn: () => ifMade(api.mindMap) },
    ],
  });

  const fileCount = sources.data?.length ?? 0;
  const questionCount = quiz.data?.content.questions.length ?? 0;
  const hasMap = Boolean(mindMap.data);

  const steps: Step[] = [
    {
      label: "Add material",
      done: fileCount > 0,
      to: "/material",
      icon: "M6 3h8l4 4v14H6zM14 3v4h4",
    },
    {
      label: "Make a quiz",
      done: questionCount > 0,
      to: "/quiz",
      icon: "M9 12l2 2 4-4M6 3h12v18H6z",
    },
    {
      label: "Draw the map",
      done: hasMap,
      to: "/mind-map",
      icon: "M5 12h4m6 0h4M9 12a3 3 0 106 0 3 3 0 00-6 0zM3 8v8m18-8v8",
    },
    {
      label: "Ask Nib",
      done: false,
      to: "/chat",
      icon: "M4 5h16v10H9l-5 4z",
    },
  ];

  // What Nib says depends on how far along the set is, so the line is never
  // generic encouragement with nothing behind it.
  const line =
    fileCount === 0
      ? "Nothing here yet. Feed me a PDF and I will do the rest."
      : questionCount > 0
        ? `${questionCount} question${questionCount === 1 ? " is" : "s are"} waiting. Bet you cannot get them all!`
        : "Your material is in. Shall we turn it into questions?";

  return (
    <div className="flex flex-col gap-7">
      {/* Hero */}
      <div
        className={cn(
          "relative overflow-hidden rounded-3xl px-7 py-9",
          "bg-gradient-to-br from-brand-200 via-brand-100 to-ink-100",
        )}
      >
        <div className="flex items-center justify-between gap-6">
          <Mascot className="size-28 shrink-0 drop-shadow-lg sm:size-32" />
          <p className="text-right text-2xl font-bold leading-snug text-ink-900 sm:text-3xl">
            Dive in. Quiz up.
            <br />
            Remember it.
          </p>
        </div>
      </div>

      <div>
        {editing === null ? (
          <div className="flex items-center gap-2">
            <h1 className="text-3xl font-bold tracking-tight text-ink-900">
              {workspace.data?.name ?? (
                <span className="text-ink-500">Loading…</span>
              )}
            </h1>
            {workspace.data && (
              <button
                type="button"
                aria-label="Rename this set"
                onClick={() => setEditing(workspace.data.name)}
                className="rounded-lg p-1.5 text-ink-500 transition hover:bg-ink-200/60 hover:text-ink-900"
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="size-[18px]"
                >
                  <path d="M4 20h4L19 9a2.1 2.1 0 0 0-3-3L5 17z" />
                </svg>
              </button>
            )}
          </div>
        ) : (
          <form
            className="flex items-center gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              const name = editing.trim();
              if (name) rename.mutate(name);
            }}
          >
            <input
              autoFocus
              value={editing}
              maxLength={100}
              onChange={(event) => setEditing(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Escape") setEditing(null);
              }}
              className={cn(
                "min-w-0 flex-1 rounded-xl border border-ink-300 bg-card-raised",
                "px-3 py-2 text-2xl font-bold text-ink-900 outline-none",
                "focus:border-brand-400",
              )}
            />
            <button
              type="submit"
              disabled={rename.isPending}
              className="rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-medium text-white disabled:opacity-60"
            >
              {rename.isPending ? "Saving…" : "Save"}
            </button>
            <button
              type="button"
              onClick={() => setEditing(null)}
              className="rounded-xl px-3 py-2.5 text-sm text-ink-500 hover:text-ink-900"
            >
              Cancel
            </button>
          </form>
        )}
        <div className="mt-2">
          <ErrorNote error={rename.error} />
        </div>

        {/* Nib, with something specific to say */}
        <div className="mt-4 flex items-center gap-3">
          <Mascot className="size-14 shrink-0" />
          <p
            className={cn(
              "relative rounded-2xl border border-ink-200 bg-card-raised",
              "px-4 py-3 text-sm text-ink-700",
            )}
          >
            <span
              className={cn(
                "absolute -left-1.5 top-1/2 size-3 -translate-y-1/2 rotate-45",
                "border-b border-l border-ink-200 bg-card-raised",
              )}
              aria-hidden="true"
            />
            {line}
          </p>
        </div>
      </div>

      <Card className="px-6 py-6">
        <Track steps={steps} />
      </Card>

      <div className="grid gap-4 sm:grid-cols-3">
        {[
          {
            value: fileCount,
            label: fileCount === 1 ? "file of material" : "files of material",
            to: "/material",
          },
          {
            value: questionCount,
            label: questionCount === 1 ? "question" : "questions",
            to: "/quiz",
          },
          { value: hasMap ? 1 : 0, label: "mind map", to: "/mind-map" },
        ].map((stat) => (
          <Link key={stat.label} to={stat.to}>
            <Card className="px-5 py-5 transition hover:border-brand-400">
              <p className="text-3xl font-bold text-ink-900">
                {sources.isPending ? <Spinner /> : stat.value}
              </p>
              <p className="mt-1 text-sm text-ink-500">{stat.label}</p>
            </Card>
          </Link>
        ))}
      </div>
    </div>
  );
}

/**
 * Shared by both artifact queries. A 404 from /api/quiz or /api/mind-map means
 * "not generated yet", which is a state to draw rather than an error to
 * report. Anything else is a real failure and is left to throw.
 */
async function ifMade<T>(load: () => Promise<T>) {
  try {
    return await load();
  } catch (error) {
    if (error instanceof ApiError && error.isMissing) return null;
    throw error;
  }
}
