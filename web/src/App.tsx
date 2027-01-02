import { Navigate, Route, Routes } from "react-router-dom";
import { Shell } from "./components/Shell";
import { Chat } from "./pages/Chat";
import { Files } from "./pages/Files";
import { Library } from "./pages/Library";
import { Start } from "./pages/Start";
import { Study } from "./pages/Study";
import { getToken } from "./lib/session";

/** Without a token every call would 401, so the start screen comes first. */
function RequireWorkspace({ children }: { children: React.ReactNode }) {
  if (!getToken()) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route
        path="/"
        element={getToken() ? <Navigate to="/library" replace /> : <Start />}
      />
      <Route
        element={
          <RequireWorkspace>
            <Shell />
          </RequireWorkspace>
        }
      >
        <Route path="/library" element={<Library />} />
        <Route path="/study" element={<Study />} />
        <Route path="/chat" element={<Chat />} />
        <Route path="/files" element={<Files />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
