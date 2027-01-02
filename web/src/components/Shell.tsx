import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { clearSession, getName } from "../lib/session";
import { Button } from "./ui";
import { cn } from "../lib/format";

const LINKS = [
  { to: "/library", label: "Library", hint: "Material you have added" },
  { to: "/study", label: "Study", hint: "Quiz and mind map" },
  { to: "/chat", label: "Chat", hint: "Ask your material" },
  { to: "/files", label: "Files", hint: "Stored attachments" },
];

function Icon({ name }: { name: string }) {
  // Four small glyphs, drawn rather than pulled in as a dependency.
  const paths: Record<string, string> = {
    Library: "M4 5h10v14H4zM16 5h4v14h-4z",
    Study: "M4 6h16v12H4zm4 3h8M8 12h8M8 15h5",
    Chat: "M4 5h16v10H9l-5 4z",
    Files: "M5 4h8l6 6v10H5zM13 4v6h6",
  };
  return (
    <svg
      viewBox="0 0 24 24"
      className="size-4 shrink-0"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={paths[name]} />
    </svg>
  );
}

export function Shell() {
  const navigate = useNavigate();
  // Also the liveness check: a 401 here means the stored token is no longer
  // good, and the guard sends the user back to the start screen.
  const workspace = useQuery({
    queryKey: ["workspace"],
    queryFn: api.currentWorkspace,
    retry: false,
  });

  function signOut() {
    clearSession();
    navigate("/", { replace: true });
  }

  return (
    <div className="flex min-h-full">
      <aside
        className={cn(
          "hidden w-64 shrink-0 flex-col border-r border-ink-200 bg-white",
          "px-4 py-6 md:flex",
        )}
      >
        <div className="px-2">
          <div className="text-sm font-semibold tracking-tight text-ink-900">
            Study Workspace
          </div>
          <div className="mt-0.5 truncate text-xs text-ink-500">
            {workspace.data?.name ?? getName()}
          </div>
        </div>

        <nav className="mt-7 flex flex-col gap-1">
          {LINKS.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 rounded-xl px-3 py-2 text-sm",
                  "transition",
                  isActive
                    ? "bg-brand-50 font-medium text-brand-700"
                    : "text-ink-600 hover:bg-ink-50",
                )
              }
            >
              <Icon name={link.label} />
              {link.label}
            </NavLink>
          ))}
        </nav>

        <div className="mt-auto px-2 pt-6">
          <Button variant="ghost" size="sm" onClick={signOut}>
            Leave workspace
          </Button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header
          className={cn(
            "flex items-center gap-2 border-b border-ink-200 bg-white px-4",
            "py-3 md:hidden",
          )}
        >
          {LINKS.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              className={({ isActive }) =>
                cn(
                  "rounded-lg px-3 py-1.5 text-sm",
                  isActive
                    ? "bg-brand-50 font-medium text-brand-700"
                    : "text-ink-600",
                )
              }
            >
              {link.label}
            </NavLink>
          ))}
        </header>

        <main className="mx-auto w-full max-w-5xl flex-1 px-5 py-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
