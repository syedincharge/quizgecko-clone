import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import type { SourceReference } from "../lib/api";
import { Button, Card, ErrorNote, PageHeader, Spinner } from "../components/ui";
import { cn } from "../lib/format";

const MAX_QUESTION = 2000; // what ChatRequest accepts

function stamp(seconds?: number | null): string | null {
  if (seconds === null || seconds === undefined) return null;
  const whole = Math.floor(seconds);
  const minutes = Math.floor(whole / 60);
  return `${minutes}:${String(whole % 60).padStart(2, "0")}`;
}

function Citations({ sources }: { sources: SourceReference[] }) {
  const [open, setOpen] = useState(false);
  if (sources.length === 0) return null;
  return (
    <div className="mt-3 border-t border-ink-100 pt-3">
      <button
        onClick={() => setOpen((value) => !value)}
        className="text-xs font-medium text-brand-700 hover:underline"
      >
        {open ? "Hide" : "Show"} {sources.length}{" "}
        {sources.length === 1 ? "passage" : "passages"} this came from
      </button>
      {open && (
        <ul className="rise mt-2 flex flex-col gap-2">
          {sources.map((source) => {
            const from = stamp(source.start_time);
            return (
              <li
                key={source.chunk_id}
                className="rounded-lg bg-ink-50 px-3 py-2"
              >
                <p className="text-xs font-medium text-ink-600">
                  {source.filename}
                  {from && <span className="text-ink-400"> · at {from}</span>}
                </p>
                <p className="prose-plain mt-1 text-xs text-ink-500">
                  {source.text.slice(0, 400)}
                  {source.text.length > 400 && "…"}
                </p>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

export function Chat() {
  const client = useQueryClient();
  const [question, setQuestion] = useState("");
  const bottom = useRef<HTMLDivElement>(null);

  const workspace = useQuery({
    queryKey: ["workspace"],
    queryFn: api.currentWorkspace,
  });
  const history = useQuery({
    queryKey: ["chat-history"],
    queryFn: api.chatHistory,
  });

  const ask = useMutation({
    mutationFn: (value: string) => api.ask(value),
    onSuccess: () => {
      setQuestion("");
      client.invalidateQueries({ queryKey: ["chat-history"] });
    },
  });

  const messages = history.data?.messages ?? [];

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, ask.isPending]);

  function send(value: string) {
    const text = value.trim();
    if (text && !ask.isPending) ask.mutate(text.slice(0, MAX_QUESTION));
  }

  return (
    <>
      <PageHeader
        title="Chat"
        subtitle="Answered from your material only, with the passages used."
      />

      <Card className="flex min-h-[28rem] flex-col">
        <div className="flex-1 overflow-y-auto px-5 py-5">
          {history.isPending && <Spinner label="Loading the conversation" />}
          <ErrorNote error={history.error} />

          {!history.isPending && messages.length === 0 && (
            <div className="py-6 text-center">
              <p className="font-medium text-ink-700">
                Ask something about your material
              </p>
              <p className="mx-auto mt-1 max-w-md text-sm text-ink-500">
                A follow-up like “explain that more” works: the recent turns
                are kept, so “that” is resolved before anything is searched.
              </p>
              {(workspace.data?.suggested_questions?.length ?? 0) > 0 && (
                <div className="mt-5 flex flex-wrap justify-center gap-2">
                  {workspace.data?.suggested_questions.map((suggestion) => (
                    <button
                      key={suggestion}
                      onClick={() => send(suggestion)}
                      className={cn(
                        "rounded-full border border-ink-200 bg-white px-3",
                        "py-1.5 text-sm text-ink-700 hover:border-brand-300",
                        "hover:bg-brand-50",
                      )}
                    >
                      {suggestion}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="flex flex-col gap-4">
            {messages.map((message) => {
              const mine = message.role === "user";
              return (
                <div
                  key={message.id}
                  className={cn("flex", mine ? "justify-end" : "justify-start")}
                >
                  <div
                    className={cn(
                      "max-w-[42rem] rounded-2xl px-4 py-3 text-sm",
                      mine
                        ? "bg-brand-600 text-white"
                        : "border border-ink-200 bg-white text-ink-800",
                    )}
                  >
                    <p className="prose-plain">{message.content}</p>
                    {!mine && <Citations sources={message.sources} />}
                  </div>
                </div>
              );
            })}

            {ask.isPending && (
              <div className="flex justify-start">
                <div
                  className={cn(
                    "rounded-2xl border border-ink-200 bg-white px-4 py-3",
                  )}
                >
                  <Spinner label="Reading your material" />
                </div>
              </div>
            )}
          </div>
          <div ref={bottom} />
        </div>

        <div className="border-t border-ink-200 px-5 py-4">
          <ErrorNote error={ask.error} />
          <form
            className="mt-2 flex gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              send(question);
            }}
          >
            <input
              value={question}
              maxLength={MAX_QUESTION}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="Ask about your material…"
              className={cn(
                "min-w-0 flex-1 rounded-xl border border-ink-200 px-3 py-2.5",
                "text-sm outline-none focus:border-brand-400",
                "focus:ring-2 focus:ring-brand-100",
              )}
            />
            <Button type="submit" disabled={ask.isPending || !question.trim()}>
              Ask
            </Button>
          </form>
        </div>
      </Card>
    </>
  );
}
