import { useMemo, useState } from "react";
import type { QuizContent, Source } from "../lib/api";
import { Button, Card } from "./ui";
import { cn } from "../lib/format";

interface Props {
  quiz: QuizContent;
  /** To turn a question's source_ids into the file names they refer to. */
  sources: Source[];
}

export function QuizPlayer({ quiz, sources }: Props) {
  const [at, setAt] = useState(0);
  const [picked, setPicked] = useState<(string | null)[]>(() =>
    quiz.questions.map(() => null),
  );
  const [checked, setChecked] = useState<boolean[]>(() =>
    quiz.questions.map(() => false),
  );
  const [done, setDone] = useState(false);

  const names = useMemo(() => {
    const byId = new Map(sources.map((s) => [s.id, s.filename]));
    return byId;
  }, [sources]);

  const question = quiz.questions[at];
  const answer = picked[at];
  const revealed = checked[at];
  const correct = answer === question.correct_answer;
  const score = picked.filter(
    (choice, index) => choice === quiz.questions[index].correct_answer,
  ).length;

  function choose(option: string) {
    if (revealed) return; // an answered question is not changed
    setPicked((current) => current.map((v, i) => (i === at ? option : v)));
  }

  function check() {
    setChecked((current) => current.map((v, i) => (i === at ? true : v)));
  }

  function next() {
    if (at + 1 < quiz.questions.length) setAt(at + 1);
    else setDone(true);
  }

  function restart() {
    setPicked(quiz.questions.map(() => null));
    setChecked(quiz.questions.map(() => false));
    setAt(0);
    setDone(false);
  }

  if (done) {
    const share = Math.round((score / quiz.questions.length) * 100);
    return (
      <Card className="p-6">
        <h2 className="text-lg font-semibold text-ink-900">
          {score} of {quiz.questions.length} correct
        </h2>
        <div className="mt-3 h-2 overflow-hidden rounded-full bg-ink-100">
          <div
            className={cn(
              "h-full rounded-full",
              share >= 70 ? "bg-mint-500" : "bg-brand-500",
            )}
            style={{ width: `${share}%` }}
          />
        </div>

        <ol className="mt-6 flex flex-col gap-4">
          {quiz.questions.map((item, index) => {
            const chose = picked[index];
            const right = chose === item.correct_answer;
            return (
              <li
                key={index}
                className="rounded-xl border border-ink-200 px-4 py-3"
              >
                <div className="flex items-start gap-3">
                  <span
                    className={cn(
                      "mt-0.5 flex size-5 shrink-0 items-center",
                      "justify-center rounded-full text-xs font-semibold",
                      right
                        ? "bg-mint-50 text-mint-700"
                        : "bg-rose-50 text-rose-700",
                    )}
                    aria-hidden="true"
                  >
                    {right ? "✓" : "✕"}
                  </span>
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-ink-800">
                      {item.question}
                    </p>
                    {!right && (
                      <p className="mt-1 text-sm text-ink-500">
                        You chose{" "}
                        <span className="text-rose-700">
                          {chose ?? "nothing"}
                        </span>
                        . The answer is{" "}
                        <span className="text-mint-700">
                          {item.correct_answer}
                        </span>
                        .
                      </p>
                    )}
                  </div>
                </div>
              </li>
            );
          })}
        </ol>

        <Button className="mt-6" variant="outline" onClick={restart}>
          Take it again
        </Button>
      </Card>
    );
  }

  return (
    <Card className="p-6">
      <div className="flex items-center justify-between text-xs text-ink-500">
        <span>
          Question {at + 1} of {quiz.questions.length}
        </span>
        <span>{score} correct so far</span>
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-ink-100">
        <div
          className="h-full rounded-full bg-brand-500 transition-all"
          style={{ width: `${((at + 1) / quiz.questions.length) * 100}%` }}
        />
      </div>

      <h2 className="mt-5 text-lg font-medium text-ink-900">
        {question.question}
      </h2>

      <div className="mt-4 flex flex-col gap-2" role="radiogroup">
        {question.options.map((option) => {
          const chosen = answer === option;
          const isAnswer = option === question.correct_answer;
          return (
            <button
              key={option}
              role="radio"
              aria-checked={chosen}
              onClick={() => choose(option)}
              disabled={revealed}
              className={cn(
                "rounded-xl border px-4 py-3 text-left text-sm transition",
                "focus-visible:outline-2 focus-visible:outline-offset-2",
                "focus-visible:outline-brand-500",
                !revealed &&
                  (chosen
                    ? "border-brand-400 bg-brand-50 text-brand-800"
                    : "border-ink-200 bg-card hover:bg-ink-50"),
                revealed &&
                  isAnswer &&
                  "border-mint-200 bg-mint-50 text-mint-700",
                revealed &&
                  chosen &&
                  !isAnswer &&
                  "border-rose-200 bg-rose-50 text-rose-700",
                revealed &&
                  !isAnswer &&
                  !chosen &&
                  "border-ink-200 bg-card text-ink-400",
              )}
            >
              {option}
            </button>
          );
        })}
      </div>

      {revealed && (
        <div
          className={cn(
            "rise mt-4 rounded-xl border px-4 py-3",
            // Grey said nothing. The panel now carries the verdict itself, so
            // it reads before the words do.
            correct
              ? "border-mint-200 bg-mint-50"
              : "border-rose-200 bg-rose-50",
          )}
        >
          <p
            className={cn(
              "text-sm font-medium",
              correct ? "text-mint-700" : "text-rose-700",
            )}
          >
            {correct ? "Correct" : `The answer is ${question.correct_answer}`}
          </p>
          <p className="mt-1 text-sm text-ink-600">{question.explanation}</p>
          {question.source_ids.length > 0 && (
            <p className="mt-2 text-xs text-ink-500">
              From{" "}
              {question.source_ids
                .map((id) => names.get(id) ?? "material since removed")
                .join(", ")}
            </p>
          )}
        </div>
      )}

      <div className="mt-5 flex gap-2">
        {!revealed ? (
          <Button onClick={check} disabled={answer === null}>
            Check answer
          </Button>
        ) : (
          <Button onClick={next}>
            {at + 1 < quiz.questions.length ? "Next question" : "See results"}
          </Button>
        )}
      </div>
    </Card>
  );
}
