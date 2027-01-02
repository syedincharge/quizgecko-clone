// The API identifies a workspace by a bearer token it hands out once, at
// creation, and never shows again. Losing it loses the workspace, so it is
// kept here and the user is told to copy it.
const TOKEN = "quizgecko.token";
const NAME = "quizgecko.name";
const SETS = "quizgecko.sets";

export type StudySet = {
  token: string;
  name: string;
};

export function getToken(): string | null {
  return localStorage.getItem(TOKEN);
}

export function getName(): string {
  return localStorage.getItem(NAME) ?? "Workspace";
}

/**
 * Every set this browser knows a token for.
 *
 * The API has no "list my workspaces": a token names exactly one workspace and
 * nothing links two of them. So the list of sets is a browser-side record of
 * the tokens this browser has seen, not something the server can confirm. On
 * another machine the list is empty until each token is pasted in again.
 */
export function listSets(): StudySet[] {
  try {
    const raw = localStorage.getItem(SETS);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (item): item is StudySet =>
        typeof item === "object" &&
        item !== null &&
        typeof (item as StudySet).token === "string" &&
        typeof (item as StudySet).name === "string",
    );
  } catch {
    // Someone else's key, or half-written JSON. An unreadable list is the
    // same as no list: the user can always paste the token again.
    return [];
  }
}

export function setSession(token: string, name: string): void {
  localStorage.setItem(TOKEN, token);
  localStorage.setItem(NAME, name);

  const sets = listSets().filter((set) => set.token !== token);
  sets.unshift({ token, name });
  localStorage.setItem(SETS, JSON.stringify(sets));
}

/** Rename a set in the list, once the server has confirmed its real name. */
export function renameSet(token: string, name: string): void {
  const sets = listSets();
  const found = sets.find((set) => set.token === token);
  if (!found || found.name === name) return;
  found.name = name;
  localStorage.setItem(SETS, JSON.stringify(sets));
  if (localStorage.getItem(TOKEN) === token) localStorage.setItem(NAME, name);
}

/** Leave the current set. Its token stays in the list so it can be reopened. */
export function clearSession(): void {
  localStorage.removeItem(TOKEN);
  localStorage.removeItem(NAME);
}

/** Forget a set entirely. The workspace itself still exists on the server. */
export function forgetSet(token: string): void {
  localStorage.setItem(
    SETS,
    JSON.stringify(listSets().filter((set) => set.token !== token)),
  );
  if (localStorage.getItem(TOKEN) === token) clearSession();
}
