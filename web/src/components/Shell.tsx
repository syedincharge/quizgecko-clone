import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import {
  clearSession,
  getToken,
  listSets,
  renameSet,
  setSession,
} from "../lib/session";
import { Logo } from "./Logo";
import { cn } from "../lib/format";

const LINKS = [
  { to: "/overview", label: "Overview" },
  { to: "/material", label: "Material" },
  { to: "/chat", label: "Chat" },
  { to: "/quiz", label: "Quiz" },
  { to: "/mind-map", label: "Mind map" },
  { to: "/files", label: "Files" },
];

function Icon({ name }: { name: string }) {
  const paths: Record<string, string> = {
    Overview: "M4 11.5 12 5l8 6.5V19a1 1 0 0 1-1 1h-4v-5H9v5H5a1 1 0 0 1-1-1z",
    Material: "M6 3h8l4 4v14H6zM14 3v4h4",
    Chat: "M4 5h16v10H9l-5 4z",
    Quiz: "M9 12l2 2 4-4M6 3h12v18H6z",
    "Mind map": "M5 12h4m6 0h4M9 12a3 3 0 106 0 3 3 0 00-6 0zM3 8v8m18-8v8",
    Files: "M5 7h5l2 2h7v10H5z",
  };
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="size-[18px] shrink-0"
      aria-hidden="true"
    >
      <path d={paths[name]} />
    </svg>
  );
}

export function Shell() {
  const navigate = useNavigate();
  const token = getToken();

  const workspace = useQuery({
    queryKey: ["workspace"],
    queryFn: api.currentWorkspace,
  });

  // The sidebar lists sets by the name this browser recorded when each was
  // created. The server is the authority on the name, so once it answers, the
  // stored one is corrected -- otherwise a set renamed elsewhere would keep
  // showing its old name here for good.
  const serverName = workspace.data?.name;
  useEffect(() => {
    if (token && serverName) renameSet(token, serverName);
  }, [token, serverName]);

  const sets = listSets();

  function open(setToken: string, name: string) {
    if (setToken === token) return;
    setSession(setToken, name);
    // The cached answers belong to the set being left, so start clean.
    window.location.assign("/overview");
  }

  function leave() {
    clearSession();
    navigate("/", { replace: true });
  }

  return (
    <div className="flex min-h-full">
      <aside
        className={cn(
          "hidden w-[232px] shrink-0 flex-col border-r border-ink-200",
          "bg-ink-100 px-3 py-4 md:flex",
        )}
      >
        <div className="px-2">
          <Logo />
        </div>

        <button
          type="button"
          onClick={leave}
          className={cn(
            "mt-5 flex items-center justify-center gap-2 rounded-xl border",
            "border-ink-300 bg-ink-50/40 px-3 py-2.5 text-sm font-medium",
            "text-ink-800 transition hover:border-brand-400 hover:text-ink-900",
          )}
        >
          <span className="text-base leading-none">+</span> New set
        </button>

        <nav className="mt-5 flex flex-col gap-0.5">
          {LINKS.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm",
                  "transition",
                  isActive
                    ? "bg-brand-100 font-medium text-ink-900"
                    : "text-ink-600 hover:bg-ink-200/60 hover:text-ink-900",
                )
              }
            >
              <Icon name={link.label} />
              {link.label}
            </NavLink>
          ))}
        </nav>

        {sets.length > 0 && (
          <div className="mt-6 border-t border-ink-200 pt-5">
            <p className="px-3 text-xs font-medium text-ink-500">My sets</p>
            <ul className="mt-2 flex flex-col gap-0.5">
              {sets.map((set) => {
                const current = set.token === token;
                return (
                  <li key={set.token}>
                    <button
                      type="button"
                      onClick={() => open(set.token, set.name)}
                      className={cn(
                        "flex w-full items-center gap-2.5 rounded-xl px-3",
                        "py-2 text-left text-sm transition",
                        current
                          ? "bg-brand-100 font-medium text-ink-900"
                          : "text-ink-600 hover:bg-ink-200/60 hover:text-ink-900",
                      )}
                    >
                      <span
                        className={cn(
                          "size-2 shrink-0 rounded-full",
                          current ? "bg-brand-400" : "bg-ink-400",
                        )}
                      />
                      <span className="truncate">
                        {current ? (workspace.data?.name ?? set.name) : set.name}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        <div className="mt-auto px-3 pt-6">
          <p className="text-xs leading-relaxed text-ink-500">
            Sets live in this browser. Copy a token from Files to open one
            somewhere else.
          </p>
        </div>
      </aside>

      {/* Narrow screens get the same destinations as a scrolling strip. */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header
          className={cn(
            "flex items-center gap-4 overflow-x-auto border-b border-ink-200",
            "bg-ink-100 px-4 py-3 md:hidden",
          )}
        >
          <Logo />
          <nav className="flex gap-1">
            {LINKS.map((link) => (
              <NavLink
                key={link.to}
                to={link.to}
                className={({ isActive }) =>
                  cn(
                    "whitespace-nowrap rounded-lg px-3 py-1.5 text-sm",
                    isActive
                      ? "bg-brand-100 font-medium text-ink-900"
                      : "text-ink-600",
                  )
                }
              >
                {link.label}
              </NavLink>
            ))}
          </nav>
        </header>

        <main className="min-w-0 flex-1 px-5 py-7 lg:px-8">
          <div className="mx-auto max-w-5xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
