import { Navigate, Route, Routes } from "react-router-dom";
import { Shell } from "./components/Shell";
import { Chat } from "./pages/Chat";
import { Files } from "./pages/Files";
import { Library } from "./pages/Library";
import { Overview } from "./pages/Overview";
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
        element={getToken() ? <Navigate to="/overview" replace /> : <Start />}
      />
      <Route
        element={
          <RequireWorkspace>
            <Shell />
          </RequireWorkspace>
        }
      >
        <Route path="/overview" element={<Overview />} />
        <Route path="/material" element={<Library />} />
        <Route path="/quiz" element={<Study only="quiz" />} />
        <Route path="/mind-map" element={<Study only="mind_map" />} />
        <Route path="/chat" element={<Chat />} />
        <Route path="/files" element={<Files />} />
      </Route>
      {/* The two paths the app used before its destinations were split. */}
      <Route path="/library" element={<Navigate to="/material" replace />} />
      <Route path="/study" element={<Navigate to="/quiz" replace />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
