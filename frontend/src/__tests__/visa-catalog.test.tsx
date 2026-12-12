// All Visas page: every catalog visa, grouped, searchable, each linked to its official page.

import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import VisaCatalog from "@/components/catalog/VisaCatalog";
import { matchesQuery } from "@/lib/catalog";
import { CATALOG, installFakeBackend } from "./fakeBackend";

describe("All Visas page", () => {
  it("lists every visa by category with its official source", async () => {
    installFakeBackend();
    render(<VisaCatalog />);
    const cards = await screen.findAllByTestId("visa-card");
    expect(cards).toHaveLength(4);
    expect(screen.getByRole("heading", { name: "Work" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Green cards (permanent residence)" })).toBeInTheDocument();

    const tn = cards.find((c) => c.id === "TN")!;
    expect(tn).toHaveTextContent("Citizens of Canada and Mexico only.");
    expect(within(tn).getByRole("link", { name: "TN - USCIS" })).toHaveAttribute("href", "https://www.uscis.gov/tn");

    const h1b = cards.find((c) => c.id === "H-1B")!;
    expect(h1b).toHaveTextContent("Full checklist");
    expect(within(h1b).getByRole("link", { name: /Open the full checklist/ })).toHaveAttribute("href", "/requirements/H-1B");
  });

  it("filters by search and by category", async () => {
    installFakeBackend();
    const user = userEvent.setup();
    render(<VisaCatalog />);
    await screen.findAllByTestId("visa-card");

    await user.type(screen.getByRole("searchbox"), "canada");
    expect(screen.getAllByTestId("visa-card").map((c) => c.id)).toEqual(["TN"]);

    await user.clear(screen.getByRole("searchbox"));
    await user.click(screen.getByRole("button", { name: "Green cards (permanent residence)" }));
    expect(screen.getAllByTestId("visa-card").map((c) => c.id)).toEqual(["EB-2"]);

    await user.click(screen.getByRole("button", { name: /^All/ }));
    await user.type(screen.getByRole("searchbox"), "K-1");
    expect(screen.queryByTestId("visa-card")).not.toBeInTheDocument();
    expect(screen.getByText(/VisaPath may not cover it yet/)).toBeInTheDocument();
  });

  it("matches codes regardless of hyphens and case", () => {
    const o1 = CATALOG.categories[0].entries.find((e) => e.code === "O-1")!;
    expect(matchesQuery(o1, "o1")).toBe(true);
    expect(matchesQuery(o1, "O-1")).toBe(true);
    expect(matchesQuery(o1, "nurse")).toBe(false);
  });

  it("shows an error if the list can't load", async () => {
    installFakeBackend();
    (globalThis.fetch as unknown as { mockImplementationOnce: (f: () => never) => void }).mockImplementationOnce(() => {
      throw new TypeError("Failed to fetch");
    });
    render(<VisaCatalog />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/Could not reach the server/);
  });
});
