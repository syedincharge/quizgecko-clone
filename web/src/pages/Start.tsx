import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { api } from "../lib/api";
import { setSession } from "../lib/session";
import { Button, Card, ErrorNote } from "../components/ui";
import { Logo } from "../components/Logo";
import { cn } from "../lib/format";

// The four steps follow the shape of a study tool's landing page: what you
// bring, what is made from it, what you do with the result, what happens next.
// The wording is this app's own -- it describes what these endpoints actually
// do, which is narrower than a commercial product's promise.
const STEPS = [
  {
    step: "Step 1",
    title: "Start with material you trust",
    body: "A PDF, slide deck, image, recording, video, or a link. It is read, cut into passages, and indexed against your workspace.",
  },
  {
    step: "Step 2",
    title: "Practise recall in more than one way",
    body: "A graded quiz and a mind map are written from the same passages, so you can drill detail or see how the parts connect.",
  },
  {
    step: "Step 3",
    title: "Check every answer against the source",
    body: "Each question names the file it came from, and each chat answer shows the exact passages behind it.",
  },
  {
    step: "Step 4",
    title: "Keep the thread going",
    body: "The chat remembers the turns before it, so a follow-up like \u201cwhy is that?\u201d is understood without repeating yourself.",
  },
];

const MAKES = [
  {
    title: "Quizzes",
    body: "Multiple choice, graded as you go, with an explanation and a citation after every answer.",
    icon: "M9 12l2 2 4-4M7.5 4h9a2 2 0 012 2v12a2 2 0 01-2 2h-9a2 2 0 01-2-2V6a2 2 0 012-2z",
  },
  {
    title: "Mind maps",
    body: "The topics in your material and the links between them, drawn as a diagram you can read at a glance.",
    icon: "M5 12h4m6 0h4M9 12a3 3 0 106 0 3 3 0 00-6 0zM3 9v6m18-6v6",
  },
  {
    title: "Grounded answers",
    body: "Ask anything about your material. If it is not in there, it says so rather than inventing an answer.",
    icon: "M4 5h16v10H9l-5 4zM9 9h6M9 12h4",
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
    <div className="min-h-full bg-ink-50">
      <header className="sticky top-0 z-10 border-b border-ink-200 bg-ink-50/85 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3.5">
          <Logo />
          <a
            href="#start"
            className={cn(
              "rounded-full bg-brand-600 px-4 py-2 text-sm font-medium",
              "text-white transition hover:bg-brand-700",
            )}
          >
            Start a workspace
          </a>
        </div>
      </header>

      {/* Hero */}
      <section className="relative overflow-hidden bg-gradient-to-b from-brand-50 via-ink-50 to-ink-50">
        <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 py-16 lg:grid-cols-[1.05fr_1fr] lg:py-24">
          <div>
            <p
              className={cn(
                "inline-flex items-center gap-2 rounded-full border",
                "border-brand-200 bg-card px-3 py-1 text-xs font-medium",
                "text-brand-700",
              )}
            >
              <span className="size-1.5 rounded-full bg-brand-500" />
              Built from your material, cited back to it
            </p>
            <h1
              className={cn(
                "mt-5 text-4xl font-semibold leading-[1.1] tracking-tight",
                "text-ink-900 sm:text-5xl",
              )}
            >
              Study what you have.
              <br />
              <span className="text-brand-600">One quiz at a time.</span>
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-relaxed text-ink-600">
              Turn your notes, slides, readings and lecture recordings into
              practice questions, mind maps and answers you can check. Nothing
              is invented: every line points back to the passage it came from.
            </p>

            <dl className="mt-8 flex flex-wrap gap-x-8 gap-y-3">
              {[
                ["PDF, audio, video, images", "Anything you study from"],
                ["Every answer cited", "Down to the passage"],
              ].map(([term, detail]) => (
                <div key={term}>
                  <dt className="text-sm font-medium text-ink-800">{term}</dt>
                  <dd className="text-xs text-ink-500">{detail}</dd>
                </div>
              ))}
            </dl>
          </div>

          {/* Start card */}
          <Card id="start" className="scroll-mt-20 p-6 shadow-lg shadow-ink-900/5">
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

            <p className="mt-4 text-xs leading-relaxed text-ink-500">
              Your workspace is identified by a token the API issues once. It is
              kept in this browser. Clearing site data loses the workspace, so
              copy it from Files once you are in.
            </p>

            <div className="mt-5 border-t border-ink-100 pt-5">
              <h3 className="text-sm font-semibold text-ink-900">
                Already have a token?
              </h3>
              <form className="mt-2.5 flex gap-2" onSubmit={resume}>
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
            </div>
          </Card>
        </div>
      </section>

      {/* What you can make */}
      <section className="border-t border-ink-200 bg-ink-100/40">
        <div className="mx-auto max-w-6xl px-5 py-16">
          <h2 className="text-center text-2xl font-semibold tracking-tight text-ink-900">
            Three ways to work the same material
          </h2>
          <div className="mt-10 grid gap-5 sm:grid-cols-3">
            {MAKES.map((make) => (
              <Card key={make.title} className="p-6">
                <span className="grid size-10 place-items-center rounded-xl bg-brand-50 text-brand-600">
                  <svg
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.7"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    className="size-5"
                    aria-hidden="true"
                  >
                    <path d={make.icon} />
                  </svg>
                </span>
                <h3 className="mt-4 text-base font-semibold text-ink-900">
                  {make.title}
                </h3>
                <p className="mt-1.5 text-sm leading-relaxed text-ink-500">
                  {make.body}
                </p>
              </Card>
            ))}
          </div>
        </div>
      </section>

      {/* How it works */}
      <section className="border-t border-ink-200 bg-ink-50">
        <div className="mx-auto max-w-6xl px-5 py-16">
          <h2 className="text-center text-2xl font-semibold tracking-tight text-ink-900">
            Turn your material into exam-ready practice
          </h2>
          <p className="mx-auto mt-3 max-w-xl text-center text-ink-500">
            Four steps, and you can check the working at every one of them.
          </p>

          <ol className="mt-12 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map((step, index) => (
              <li key={step.title} className="relative">
                <span
                  className={cn(
                    "flex size-9 items-center justify-center rounded-xl",
                    "bg-brand-600 text-sm font-semibold text-white",
                  )}
                >
                  {index + 1}
                </span>
                <p className="mt-4 text-xs font-medium uppercase tracking-wide text-brand-600">
                  {step.step}
                </p>
                <h3 className="mt-1.5 text-base font-semibold text-ink-900">
                  {step.title}
                </h3>
                <p className="mt-1.5 text-sm leading-relaxed text-ink-500">
                  {step.body}
                </p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <footer className="border-t border-ink-200 bg-ink-100/40">
        <div className="mx-auto flex max-w-6xl flex-col items-center gap-3 px-5 py-10 sm:flex-row sm:justify-between">
          <Logo />
          <p className="text-xs text-ink-500">
            A personal project. Your material stays in your own workspace.
          </p>
        </div>
      </footer>
    </div>
  );
}
