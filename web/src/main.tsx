import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import App from "./App";
import { ApiError } from "./lib/api";
import { clearSession } from "./lib/session";
import "./index.css";

const client = new QueryClient({
  queryCache: new QueryCache({
    onError: (error) => {
      // A token the server no longer accepts should not leave the user on a
      // page of failures: drop it and let the guard show the start screen.
      if (error instanceof ApiError && error.isUnauthorized) {
        clearSession();
        window.location.replace("/");
      }
    },
  }),
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
      // Generating and uploading are slow and deliberate; nothing changes
      // behind the user's back, so cached data stays put until invalidated.
      staleTime: 30_000,
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
