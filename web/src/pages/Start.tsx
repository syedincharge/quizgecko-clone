import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { api } from "../lib/api";
import { setSession } from "../lib/session";
import { Button, Card, ErrorNote } from "../components/ui";
import { cn } from "../lib/format";

const STEPS = [
  {
    title: "Add your material",
    body: "A PDF, slide deck, image, recording, video or a link. Each one is read, cut into passages and indexed.",
  },
  {
    title: "Generate a quiz or a mind map",
    body: "Questions are written from your material alone, each one citing the passage it came from.",
  },
  {
    title: "Ask it questions",
    body: "Answers are drawn from your own passages, and say the material does not cover it rather than guess.",
  },
];

export function Start() {
  const navigate = useNavigate();
  const [name, setName] = useState("My Workspace");
  const [token, setToken] = useState("");

  const create = useMutation({
    mutationFn: () => api.createWorkspace(name.trim() || "My Workspace"),
    onSuccess: (workspace) => {
      setSession(workspace.access_token, workspace.name);
      navigate("/library", { replace: true });
    },
  });

  function resume(event: React.FormEvent) {
    event.preventDefault();
    const value = token.trim();
    if (!value) return;
    // Proved by the first request the shell makes: a bad token lands back here.
    setSession(value, "Workspace");
    navigate("/library", { replace: true });
  }

  return (
    <div className="min-h-full bg-gradient-to-b from-brand-50 to-ink-50">
      <div className="mx-auto max-w-5xl px-5 py-16">
        <header className="max-w-2xl">
          <p
            className={cn(
              "inline-flex rounded-full border border-brand-200 bg-white px-3",
              "py-1 text-xs font-medium text-brand-700",
            )}
          >
            Turn your own material into study material
          </p>
          <h1
            className={cn(
              "mt-5 text-4xl font-semibold tracking-tight text-ink-900",
              "sm:text-5xl",
            )}
          >
            Quizzes and mind maps from what you are actually studying.
          </h1>
          <p className="mt-4 text-lg text-ink-600">
            Upload a document, a lecture recording or a link. Everything that
            comes back is built from that material and cites it, so you can
            check any answer against the source.
          </p>
        </header>

        <div className="mt-12 grid items-start gap-6 lg:grid-cols-[1.1fr_1fr]">
          <Card className="p-6">
            <h2 className="text-lg font-semibold text-ink-900">
              Start a workspace
            </h2>
            <p className="mt-1 text-sm text-ink-500">
              One workspace holds your material, its quiz, its mind map and its
              chat.
            </p>

            <label
              className="mt-5 block text-sm font-medium text-ink-700"
              htmlFor="workspace-name"
            >
              Name it
            </label>
            <input
              id="workspace-name"
              value={name}
              maxLength={100}
              onChange={(event) => setName(event.target.value)}
              className={cn(
                "mt-1.5 w-full rounded-xl border border-ink-200 px-3 py-2.5",
                "text-sm outline-none focus:border-brand-400",
                "focus:ring-2 focus:ring-brand-100",
              )}
            />

            <Button
              className="mt-4 w-full"
              onClick={() => create.mutate()}
              disabled={create.isPending}
            >
              {create.isPending ? "Creating…" : "Create workspace"}
            </Button>

            <div className="mt-4">
              <ErrorNote error={create.error} />
            </div>

            <p className="mt-4 text-xs text-ink-500">
              Your workspace is identified by a token the API issues once. It is
              kept in this browser. Clearing site data loses the workspace, so
              copy it from Files once you are in.
            </p>
          </Card>

          <div className="flex flex-col gap-6">
            <Card className="p-6">
              <h2 className="text-sm font-semibold text-ink-900">
                How it works
              </h2>
              <ol className="mt-4 flex flex-col gap-4">
                {STEPS.map((step, index) => (
                  <li key={step.title} className="flex gap-3">
                    <span
                      className={cn(
                        "mt-0.5 flex size-6 shrink-0 items-center",
                        "justify-center rounded-full bg-brand-100 text-xs",
                        "font-semibold text-brand-700",
                      )}
                    >
                      {index + 1}
                    </span>
                    <div>
                      <p className="text-sm font-medium text-ink-800">
                        {step.title}
                      </p>
                      <p className="mt-0.5 text-sm text-ink-500">
                        {step.body}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>
            </Card>

            <Card className="p-6">
              <h2 className="text-sm font-semibold text-ink-900">
                Already have a token?
              </h2>
              <form className="mt-3 flex gap-2" onSubmit={resume}>
                <input
                  value={token}
                  onChange={(event) => setToken(event.target.value)}
                  placeholder="Paste your workspace token"
                  className={cn(
                    "min-w-0 flex-1 rounded-xl border border-ink-200 px-3",
                    "py-2 text-sm outline-none focus:border-brand-400",
                    "focus:ring-2 focus:ring-brand-100",
                  )}
                />
                <Button variant="outline" type="submit">
                  Open
                </Button>
              </form>
            </Card>
          </div>
        </div>
      </div>
    </div>
  );
}
