// The API identifies a workspace by a bearer token it hands out once, at
// creation, and never shows again. Losing it loses the workspace, so it is
// kept here and the user is told to copy it.
const TOKEN = "quizgecko.token";
const NAME = "quizgecko.name";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN);
}

export function setSession(token: string, name: string): void {
  localStorage.setItem(TOKEN, token);
  localStorage.setItem(NAME, name);
}

export function getName(): string {
  return localStorage.getItem(NAME) ?? "Workspace";
}

export function clearSession(): void {
  localStorage.removeItem(TOKEN);
  localStorage.removeItem(NAME);
}
