// Render the app (or a part of it) at a route, with a fresh query client and a fake EventSource.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { EventSourceContext } from "../api/events";
import { AppRoutes } from "../App";
import { fakeEventSource } from "./eventsource";

export function testClient(): QueryClient {
  return new QueryClient({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } } });
}

function Where() {
  const loc = useLocation();
  return <div data-testid="location">{loc.pathname}</div>;
}

export function renderApp(path: string, client = testClient()) {
  const utils = render(
    <QueryClientProvider client={client}>
      <EventSourceContext.Provider value={fakeEventSource}>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="*" element={<Where />} />
          </Routes>
          <AppRoutes />
        </MemoryRouter>
      </EventSourceContext.Provider>
    </QueryClientProvider>,
  );
  return { ...utils, client };
}
