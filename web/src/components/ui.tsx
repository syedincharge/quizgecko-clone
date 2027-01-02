import type { ButtonHTMLAttributes, ReactNode } from "react";
import { ApiError } from "../lib/api";
import { cn } from "../lib/format";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "ghost" | "outline" | "danger";
  size?: "sm" | "md";
};

export function Button({
  variant = "primary",
  size = "md",
  className,
  ...rest
}: ButtonProps) {
  const base =
    "inline-flex items-center justify-center gap-2 rounded-xl font-medium " +
    "transition focus-visible:outline-2 focus-visible:outline-offset-2 " +
    "focus-visible:outline-brand-500 disabled:opacity-50 " +
    "disabled:cursor-not-allowed";
  const sizes = { sm: "px-3 py-1.5 text-sm", md: "px-4 py-2.5 text-sm" };
  const variants = {
    primary: "bg-brand-600 text-white hover:bg-brand-700 shadow-sm",
    outline: "border border-ink-200 bg-card text-ink-700 hover:bg-ink-50",
    ghost: "text-ink-600 hover:bg-ink-100",
    danger: "border border-rose-200 bg-card text-rose-700 hover:bg-rose-50",
  };
  return (
    <button
      className={cn(base, sizes[size], variants[variant], className)}
      {...rest}
    />
  );
}

export function Card({
  className,
  children,
  id,
}: {
  className?: string;
  children: ReactNode;
  /** Only for a card a link jumps to, such as the one the hero scrolls to. */
  id?: string;
}) {
  return (
    <div
      id={id}
      className={cn(
        "rounded-2xl border border-ink-200 bg-card shadow-sm",
        className,
      )}
    >
      {children}
    </div>
  );
}

const TONES = {
  pdf: "bg-rose-50 text-rose-700 border-rose-200",
  docx: "bg-brand-50 text-brand-700 border-brand-200",
  pptx: "bg-amber-50 text-amber-700 border-amber-200",
  text: "bg-ink-100 text-ink-600 border-ink-200",
  image: "bg-mint-50 text-mint-700 border-mint-200",
  audio: "bg-violet-50 text-violet-700 border-violet-200",
  video: "bg-cyan-50 text-cyan-700 border-cyan-200",
  web: "bg-sky-50 text-sky-700 border-sky-200",
} as const;

export function Badge({ kind }: { kind: string }) {
  const tone = TONES[kind as keyof typeof TONES] ?? TONES.text;
  return (
    <span
      className={cn(
        "rounded-md border px-2 py-0.5 text-xs font-medium uppercase",
        "tracking-wide",
        tone,
      )}
    >
      {kind}
    </span>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 text-sm text-ink-500">
      <span
        className={cn(
          "size-4 animate-spin rounded-full border-2 border-ink-200",
          "border-t-brand-600",
        )}
        role="status"
        aria-label={label ?? "Loading"}
      />
      {label}
    </div>
  );
}

/** Says what went wrong in the API's own words, not a generic apology. */
export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  const message =
    error instanceof ApiError
      ? error.message
      : error instanceof Error
        ? error.message
        : String(error);
  return (
    <div
      className={cn(
        "rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm",
        "text-rose-700",
      )}
      role="alert"
    >
      {message}
    </div>
  );
}

export function Empty({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="px-6 py-14 text-center">
      <p className="font-medium text-ink-700">{title}</p>
      {children && (
        <div className="mx-auto mt-2 max-w-md text-sm text-ink-500">
          {children}
        </div>
      )}
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink-900">
          {title}
        </h1>
        {subtitle && <p className="mt-1 text-sm text-ink-500">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}
