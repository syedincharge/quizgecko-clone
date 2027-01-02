import { cn } from "../lib/format";

/**
 * Nib, drawn rather than fetched so the app carries no binary asset and the
 * colours follow the theme. Decorative everywhere it appears, so it is hidden
 * from assistive tech and the surrounding text carries the meaning.
 */
export function Mascot({
  className,
  happy = true,
}: {
  className?: string;
  happy?: boolean;
}) {
  return (
    <svg
      viewBox="0 0 96 96"
      className={cn("shrink-0", className)}
      aria-hidden="true"
    >
      {/* gills */}
      <g className="text-brand-400" fill="currentColor" opacity=".85">
        <path d="M26 34c-7-6-13-7-17-4 4 1 7 4 9 8 2 3 5 3 8-4z" />
        <path d="M24 44c-8-3-14-2-17 2 4 0 8 2 11 5 3 2 6 1 6-7z" />
        <path d="M70 34c7-6 13-7 17-4-4 1-7 4-9 8-2 3-5 3-8-4z" />
        <path d="M72 44c8-3 14-2 17 2-4 0-8 2-11 5-3 2-6 1-6-7z" />
      </g>
      {/* body */}
      <path
        d="M48 16c16 0 27 11 27 26 0 9-4 16-10 21l2 9c.3 1.4-1.1 2.5-2.4 1.9L54 69c-2 .4-4 .6-6 .6-16 0-27-11-27-27S32 16 48 16z"
        className="fill-rose-500"
      />
      {/* cheeks */}
      <ellipse cx="31" cy="46" rx="5" ry="3.5" className="fill-rose-700" opacity=".55" />
      <ellipse cx="65" cy="46" rx="5" ry="3.5" className="fill-rose-700" opacity=".55" />
      {/* eyes: closed and happy, or open */}
      {happy ? (
        <g
          className="stroke-ink-50"
          strokeWidth="3.5"
          strokeLinecap="round"
          fill="none"
        >
          <path d="M34 40c2-3 5-3 7 0" />
          <path d="M55 40c2-3 5-3 7 0" />
        </g>
      ) : (
        <g className="fill-ink-50">
          <circle cx="37.5" cy="40" r="3.5" />
          <circle cx="58.5" cy="40" r="3.5" />
        </g>
      )}
      {/* mouth */}
      <path
        d="M40 49c2.5 4 13.5 4 16 0z"
        className="fill-ink-50"
        opacity=".9"
      />
    </svg>
  );
}
