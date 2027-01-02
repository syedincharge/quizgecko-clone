import { cn } from "../lib/format";
import { Mascot } from "./Mascot";

/**
 * The name, set once. Every other place reads it from here, so the app is
 * renamed in one edit rather than in each screen that happens to print it.
 */
export const APP_NAME = "Quizgecko Study";

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("flex items-center gap-2.5", className)}>
      <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand-100">
        <Mascot className="size-7" />
      </span>
      <span className="text-[17px] font-bold tracking-tight text-ink-900">
        Quiz<span className="text-brand-400">gecko</span>
      </span>
    </span>
  );
}
