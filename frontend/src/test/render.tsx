// Render the app (or a part of it) at a route, with a fresh query client and a fake EventSource, under StrictMode
// like `main.tsx`, so effects run twice and the stream hook must survive it.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { StrictMode, useEffect } from "react";
import { MemoryRouter, type NavigateFunction, Route, Routes, useLocation, useNavigate } from "react-router";
import { EventSourceContext } from "../api/events";
import { AppRoutes } from "../App";
import { fakeEventSource } from "./eventsource";

export function testClient(): QueryClient {
  return new QueryClient({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } } });
}

/** Shows the current path and hands the router's `navigate` to the test, for moves no link on the page makes. */
function Where({ onNavigate }: { onNavigate: (navigate: NavigateFunction) => void }) {
  const loc = useLocation();
  const navigate = useNavigate();
  useEffect(() => onNavigate(navigate), [navigate, onNavigate]);
  return <div data-testid="location">{loc.pathname}</div>;
}

export function renderApp(path: string, client = testClient()) {
  let routerNavigate: NavigateFunction | null = null;
  const onNavigate = (n: NavigateFunction) => {
    routerNavigate = n;
  };
  const utils = render(
    <StrictMode>
      <QueryClientProvider client={client}>
        <EventSourceContext.Provider value={fakeEventSource}>
          <MemoryRouter initialEntries={[path]}>
            <Routes>
              <Route path="*" element={<Where onNavigate={onNavigate} />} />
            </Routes>
            <AppRoutes />
          </MemoryRouter>
        </EventSourceContext.Provider>
      </QueryClientProvider>
    </StrictMode>,
  );
  const navigate = (to: string) => {
    if (!routerNavigate) throw new Error("the router is not mounted");
    return routerNavigate(to);
  };
  return { ...utils, client, navigate };
}
