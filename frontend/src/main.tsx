import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Link } from "react-router";
import { RouterProvider } from "react-router/dom";
import { ApiError } from "./api";
import { Layout } from "./components/Layout";
import { Loading } from "./components/ui";
import "./index.css";
import { CasePage } from "./pages/CasePage";
import { DashboardPage } from "./pages/DashboardPage";
import { FeedPage } from "./pages/FeedPage";
import { LinksPage } from "./pages/LinksPage";
import { PostPage } from "./pages/PostPage";
import { TvPage } from "./pages/TvPage";
import { LoginPage } from "./pages/LoginPage";
import { SourcesPage } from "./pages/SourcesPage";
import { UsersPage } from "./pages/UsersPage";
import { SessionProvider, useMe, useStrings } from "./session";

const queryClient: QueryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
  queryCache: new QueryCache({
    // сессия истекла или пользователя отключили — любой 401 возвращает на страницу входа
    onError: (e, query) => {
      if (e instanceof ApiError && e.status === 401 && query.queryKey[0] !== "me") void queryClient.invalidateQueries({ queryKey: ["me"] });
    },
  }),
});

function NotFound() {
  const s = useStrings();
  return (
    <div className="space-y-3 py-10 text-center">
      <p className="text-lg font-semibold">{s.common.notFound}</p>
      <Link to="/" className="text-brand-800 hover:underline">{s.common.back}</Link>
    </div>
  );
}

/** Без входа — страница логина; любой 401 из API возвращает сюда (сессия истекла). */
function AuthGate({ children }: { children: ReactNode }) {
  const me = useMe();
  if (me.isPending) return <div className="p-10"><Loading /></div>;
  if (me.error instanceof ApiError && me.error.status === 401) return <LoginPage />;
  if (me.error) return <LoginPage />;
  return <>{children}</>;
}

const router = createBrowserRouter([
  {
    element: (
      <AuthGate>
        <Layout />
      </AuthGate>
    ),
    children: [
      { path: "/", element: <FeedPage /> },
      { path: "/cases/:id", element: <CasePage /> },
      { path: "/posts/:id", element: <PostPage /> },
      { path: "/tv", element: <TvPage /> },
      { path: "/dashboard", element: <DashboardPage /> },
      { path: "/links", element: <LinksPage /> },
      { path: "/sources", element: <SourcesPage /> },
      { path: "/users", element: <UsersPage /> },
      { path: "*", element: <NotFound /> },
    ],
  },
]);

const root = document.getElementById("root");
if (!root) throw new Error("Missing #root");

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <SessionProvider>
        <RouterProvider router={router} />
      </SessionProvider>
    </QueryClientProvider>
  </StrictMode>,
);
