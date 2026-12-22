import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { App } from "./App";

describe("App", () => {
  it("renders the Salomon workbench header and engine runtime metadata", () => {
    render(
      <App
        initialHealth={{
          status: "ok",
          deployment_mode: "self_hosted",
          edition: "mit",
          engine_version: "0.1.0",
        }}
      />,
    );

    expect(screen.getByRole("heading", { name: "Salomon" })).toBeInTheDocument();
    expect(screen.getByText("self_hosted")).toBeInTheDocument();
    expect(screen.getByText("0.1.0")).toBeInTheDocument();
  });

  it("switches to the Real Estate Underwriting workbench tab", () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Real Estate Underwriting" }));
    expect(screen.getByRole("heading", { name: "Real Estate Underwriting" })).toBeInTheDocument();
  });
});
