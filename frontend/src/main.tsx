import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Link } from "react-router";
import { RouterProvider } from "react-router/dom";
import { Layout } from "./components/Layout";
import "./index.css";
import { CasePage } from "./pages/CasePage";
import { CheckPage } from "./pages/CheckPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LinksPage } from "./pages/LinksPage";
import { QueuePage } from "./pages/QueuePage";
import { SessionProvider, useStrings } from "./session";

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } });

function NotFound() {
  const s = useStrings();
  return (
    <Link to="/" className="text-brand-800 hover:underline">
      {s.common.back}
    </Link>
  );
}

const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: "/", element: <QueuePage /> },
      { path: "/cases/:id", element: <CasePage /> },
      { path: "/dashboard", element: <DashboardPage /> },
      { path: "/links", element: <LinksPage /> },
      { path: "/check", element: <CheckPage /> },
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
