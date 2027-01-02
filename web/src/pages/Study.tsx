import { Suspense, lazy, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, api } from "../lib/api";
import type { ArtifactType, Difficulty } from "../lib/api";
import { QuizPlayer } from "../components/QuizPlayer";

// Mermaid is large and only the mind map tab needs it, so it is fetched when
// that tab is opened rather than added to the first load of every page.
const MindMapView = lazy(() =>
  import("../components/MindMapView").then((module) => ({
    default: module.MindMapView,
  })),
);
import { Button, Card, Empty, ErrorNote, PageHeader, Spinner } from "../components/ui";
import { cn, formatDate } from "../lib/format";

const DIFFICULTIES: Difficulty[] = ["beginner", "intermediate", "advanced"];

/** A 404 means "not generated yet", which is an empty state, not an error. */
function useArtifact<T>(key: string, load: () => Promise<T>) {
  return useQuery({
    queryKey: [key],
    queryFn: load,
    retry: (count, error) =>
      !(error instanceof ApiError && error.isMissing) && count < 2,
  });
}

/**
 * The quiz and the mind map are generated together and share one set of
 * controls, so one component serves both destinations. `only` fixes which of
 * the two is shown and drops the tab bar, since a tab that cannot change is
 * just a label.
 */
export function Study({ only }: { only?: "quiz" | "mind_map" } = {}) {
  const client = useQueryClient();
  const [chosen, setChosen] = useState<"quiz" | "mind_map">("quiz");
  const tab = only ?? chosen;
  const setTab = setChosen;
  const [wanted, setWanted] = useState<ArtifactType[]>(["quiz", "mind_map"]);
  const [difficulty, setDifficulty] = useState<Difficulty>("intermediate");
  const [count, setCount] = useState(10);

  const sources = useQuery({ queryKey: ["sources"], queryFn: api.listSources });
  const quiz = useArtifact("quiz", api.quiz);
  const mindMap = useArtifact("mind-map", api.mindMap);

  const generate = useMutation({
    mutationFn: () =>
      api.generate({
        artifact_types: wanted,
        difficulty,
        question_count: count,
      }),
    onSuccess: (response) => {
      if (response.results.quiz?.artifact_id) {
        client.invalidateQueries({ queryKey: ["quiz"] });
      }
      if (response.results.mind_map?.artifact_id) {
        client.invalidateQueries({ queryKey: ["mind-map"] });
      }
    },
  });

  function toggle(type: ArtifactType) {
    setWanted((current) =>
      current.includes(type)
        ? current.filter((value) => value !== type)
        : [...current, type],
    );
  }

  const noMaterial = sources.data?.length === 0;
  const failures = Object.entries(generate.data?.results ?? {}).filter(
    ([, outcome]) => outcome.error,
  );

  return (
    <>
      <PageHeader
        // The heading says what this destination is, so it agrees with the
        // sidebar link that reached it.
        title={
          only === "quiz" ? "Quiz" : only === "mind_map" ? "Mind map" : "Study"
        }
        subtitle="Generated from your material, and cited back to it."
      />

      <Card className="p-6">
        <h2 className="text-sm font-semibold text-ink-900">Generate</h2>
        <p className="mt-1 text-sm text-ink-500">
          Each run replaces what is there. Generating calls a model, so it
          takes a moment and costs a request.
        </p>

        <div className="mt-5 grid gap-5 sm:grid-cols-3">
          <div>
            <span className="text-xs font-medium text-ink-600">Make</span>
            <div className="mt-2 flex flex-col gap-2">
              {(["quiz", "mind_map"] as ArtifactType[]).map((type) => (
                <label
                  key={type}
                  className="flex items-center gap-2 text-sm text-ink-700"
                >
                  <input
                    type="checkbox"
                    checked={wanted.includes(type)}
                    onChange={() => toggle(type)}
                    className="size-4 rounded border-ink-300 accent-brand-600"
                  />
                  {type === "quiz" ? "Quiz" : "Mind map"}
                </label>
              ))}
            </div>
          </div>

          <div>
            <label
              htmlFor="difficulty"
              className="text-xs font-medium text-ink-600"
            >
              Difficulty
            </label>
            <select
              id="difficulty"
              value={difficulty}
              onChange={(event) =>
                setDifficulty(event.target.value as Difficulty)
              }
              className={cn(
                "mt-2 w-full rounded-xl border border-ink-200 bg-card px-3",
                "py-2 text-sm capitalize outline-none focus:border-brand-400",
              )}
            >
              {DIFFICULTIES.map((value) => (
                <option key={value} value={value} className="capitalize">
                  {value}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="count"
              className="text-xs font-medium text-ink-600"
            >
              Questions: {count}
            </label>
            {/* 1 to 20: the API refuses anything outside that. */}
            <input
              id="count"
              type="range"
              min={1}
              max={20}
              value={count}
              disabled={!wanted.includes("quiz")}
              onChange={(event) => setCount(Number(event.target.value))}
              // accent-* colours the filled part but leaves the rest of the
              // track at the browser default, which renders near-black here.
              className={cn(
                "mt-4 h-1.5 w-full cursor-pointer appearance-none rounded-full",
                "bg-ink-200 accent-brand-600 disabled:cursor-not-allowed",
                "disabled:opacity-50",
              )}
            />
          </div>
        </div>

        <div className="mt-5 flex flex-wrap items-center gap-3">
          <Button
            onClick={() => generate.mutate()}
            disabled={
              generate.isPending || wanted.length === 0 || noMaterial === true
            }
          >
            {generate.isPending ? "Generating…" : "Generate"}
          </Button>
          {noMaterial && (
            <span className="text-sm text-ink-500">
              Add material in the Library first.
            </span>
          )}
          {generate.isPending && (
            <Spinner label="Writing from your material" />
          )}
        </div>

        <div className="mt-4 flex flex-col gap-3">
          <ErrorNote error={generate.error} />
          {failures.map(([name, outcome]) => (
            <div
              key={name}
              className={cn(
                "rounded-xl border border-amber-200 bg-amber-50 px-4 py-3",
                "text-sm text-amber-800",
              )}
            >
              <span className="font-medium">
                {name === "mind_map" ? "Mind map" : "Quiz"}:
              </span>{" "}
              {outcome.error}
            </div>
          ))}
        </div>
      </Card>

      <div className="mt-8">
        <div
          className={cn(
            "mb-4 flex gap-1 rounded-xl bg-ink-100 p-1",
            only && "hidden",
          )}
        >
          {(
            [
              ["quiz", "Quiz"],
              ["mind_map", "Mind map"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              onClick={() => setTab(value)}
              className={cn(
                "flex-1 rounded-lg px-3 py-2 text-sm transition",
                tab === value
                  ? "bg-card font-medium text-ink-900 shadow-sm"
                  : "text-ink-500 hover:text-ink-700",
              )}
            >
              {label}
            </button>
          ))}
        </div>

        {tab === "quiz" ? (
          <Section
            state={quiz}
            empty="No quiz yet"
            emptyBody="Generate one above. Each question is written from your
              material and says which file it came from."
          >
            {quiz.data && (
              <>
                <div className="mb-3 flex items-baseline justify-between">
                  <h2 className="font-semibold text-ink-900">
                    {quiz.data.title}
                  </h2>
                  <span className="text-xs text-ink-400">
                    {formatDate(quiz.data.created_at)}
                  </span>
                </div>
                <QuizPlayer
                  // A regenerated quiz is a different quiz: start it fresh
                  // rather than keeping answers from the last one.
                  key={quiz.data.id}
                  quiz={quiz.data.content}
                  sources={sources.data ?? []}
                />
              </>
            )}
          </Section>
        ) : (
          <Section
            state={mindMap}
            empty="No mind map yet"
            emptyBody="Generate one above to see how the material fits together."
          >
            {mindMap.data && (
              <>
                <div className="mb-3 flex items-baseline justify-between">
                  <h2 className="font-semibold text-ink-900">
                    {mindMap.data.title}
                  </h2>
                  <span className="text-xs text-ink-400">
                    {formatDate(mindMap.data.created_at)}
                  </span>
                </div>
                <Suspense
                  fallback={
                    <Card className="px-5 py-6">
                      <Spinner label="Loading the diagram renderer" />
                    </Card>
                  }
                >
                  <MindMapView code={mindMap.data.content.mermaid} />
                </Suspense>
              </>
            )}
          </Section>
        )}
      </div>
    </>
  );
}

function Section<T>({
  state,
  empty,
  emptyBody,
  children,
}: {
  state: { isPending: boolean; error: unknown; data: T | undefined };
  empty: string;
  emptyBody: string;
  children: React.ReactNode;
}) {
  if (state.isPending) {
    return (
      <Card className="px-5 py-6">
        <Spinner label="Loading" />
      </Card>
    );
  }
  if (state.error instanceof ApiError && state.error.isMissing) {
    return (
      <Card>
        <Empty title={empty}>{emptyBody}</Empty>
      </Card>
    );
  }
  if (state.error) return <ErrorNote error={state.error} />;
  return <>{children}</>;
}
