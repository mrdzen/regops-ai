import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "./ErrorBoundary";

describe("ErrorBoundary", () => {
  it("shows the error instead of blanking the page, and renders again on Retry", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    let fail = true;
    function Page() {
      if (fail) throw new Error("bad summary");
      return <p>page content</p>;
    }
    render(
      <ErrorBoundary>
        <Page />
      </ErrorBoundary>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("This page could not be shown: bad summary");
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(screen.getByText("page content")).toBeInTheDocument();
  });
});
