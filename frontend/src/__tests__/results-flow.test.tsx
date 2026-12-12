// End-to-end UI flow: fill out the intake form -> redirected to results -> rendered, cited checklist.
// The API is faked in-memory (fakeBackend.ts); backend/tests/test_e2e_flow.py runs the same flow
// against the real API and database.

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import IntakeScreen from "@/components/intake/IntakeScreen";
import ResultsView from "@/components/results/ResultsView";
import { installFakeBackend } from "./fakeBackend";

const nav = vi.hoisted(() => ({ push: vi.fn(), search: new URLSearchParams() }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: nav.push }),
  useSearchParams: () => nav.search,
  useParams: () => ({}),
}));

beforeEach(() => {
  nav.push.mockReset();
  nav.search = new URLSearchParams();
});

async function fillAndSubmit(answers: { intent: "study" | "work"; offer?: string; sponsor?: string }) {
  const user = userEvent.setup();
  render(<IntakeScreen />);
  await user.selectOptions(await screen.findByLabelText(/Nationality/), "IN");
  await user.selectOptions(screen.getByLabelText(/Current status/), "in_home_country");
  if (answers.intent === "study") {
    await user.click(screen.getByRole("radio", { name: /Study/ }));
    await user.type(screen.getByLabelText(/School/), "Arizona State University");
    await user.type(screen.getByLabelText(/Program/), "M.S. Data Science");
  } else {
    await user.click(screen.getByRole("radio", { name: /Work/ }));
    await user.type(screen.getByLabelText(/Job title/), "Software Engineer");
    await user.selectOptions(screen.getByLabelText(/Job offer status/), answers.offer ?? "have_offer");
    if (answers.sponsor) await user.selectOptions(screen.getByLabelText(/sponsor an H-1B/), answers.sponsor);
  }
  await user.click(screen.getByRole("button", { name: /See my visa results/ }));
  await waitFor(() => expect(nav.push).toHaveBeenCalledTimes(1));
  const url: string = nav.push.mock.calls[0][0];
  expect(url).toMatch(/^\/results\/profile-\d+$/);
  return url.replace("/results/", "");
}

/** Follow the redirect: render what /results/{id} renders. */
function openResults(profileId: string) {
  render(<ResultsView profileId={profileId} />);
}

describe.each([
  { who: "student", intent: "study" as const, visa: "F-1", doc: "Form I-20", step: "Pay the I-901 SEVIS fee" },
  { who: "worker", intent: "work" as const, visa: "H-1B", doc: "Form I-129, Petition for a Nonimmigrant Worker", step: "Employer files Form I-129 with USCIS" },
])("$who: form submission to rendered checklist", ({ intent, visa, doc, step }) => {
  it(`lands on a populated ${visa} results page with no manual steps`, async () => {
    const backend = installFakeBackend();
    const profileId = await fillAndSubmit({ intent });

    openResults(profileId);
    expect(screen.getByRole("status")).toHaveTextContent(/Matching your answers/);

    const banner = await screen.findByTestId("match-banner");
    expect(within(banner).getByRole("heading", { level: 1 })).toHaveTextContent(visa);

    const checklist = screen.getByTestId("requirements-checklist");
    for (const group of ["Eligibility", "Documents", "Steps"]) {
      expect(within(checklist).getByRole("region", { name: group })).toBeInTheDocument();
    }
    expect(within(checklist).getByText(doc)).toBeInTheDocument();
    expect(within(checklist).getByText(step)).toBeInTheDocument();

    // Every rendered item has a working source link and a last-verified date.
    const items = within(checklist).getAllByTestId("requirement-item");
    expect(items.length).toBeGreaterThan(0);
    for (const li of items) {
      const link = within(li).getByRole("link");
      expect(link.getAttribute("href")).toMatch(/^https:\/\/[^/]+\.gov\//);
      expect(link).toHaveAttribute("target", "_blank");
      expect(within(li).getByText(/^Last verified \w{3} \d{1,2}, \d{4}$/)).toBeInTheDocument();
    }

    expect(screen.getByTestId("disclaimer")).toHaveTextContent(/Not legal advice/);
    expect(screen.queryByTestId("no-match")).not.toBeInTheDocument();
    expect(backend.calls).toEqual([
      "GET /api/intake/options",
      "POST /api/intake",
      `GET /api/match/${profileId}`,
      `GET /api/requirements/${visa}`,
    ]);
  });
});

describe("citations", () => {
  it("never renders an item without citation data", async () => {
    installFakeBackend();
    const profileId = await fillAndSubmit({ intent: "work" });
    openResults(profileId);
    await screen.findByTestId("match-banner");
    expect(screen.queryByText("Uncited requirement")).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Eligibility" })).toHaveTextContent("(1)");
  });
});

describe("no match", () => {
  it("names the missing information, links back to fix it, and looks different from a match", async () => {
    installFakeBackend();
    const profileId = await fillAndSubmit({ intent: "work", offer: "no_offer" });
    openResults(profileId);

    const panel = await screen.findByTestId("no-match");
    expect(panel).toHaveTextContent("We can't recommend a visa yet");
    expect(panel).toHaveTextContent("Job offer:");
    expect(panel).toHaveTextContent(/you need a job offer/);
    expect(screen.queryByTestId("match-banner")).not.toBeInTheDocument();
    expect(screen.queryByTestId("requirements-checklist")).not.toBeInTheDocument();
    expect(screen.getByTestId("disclaimer")).toBeInTheDocument();

    const edit = screen.getByRole("link", { name: /Edit my answers/ });
    expect(edit).toHaveAttribute("href", `/intake?from=${profileId}&fix=offer_status`);
  });

  it("pre-fills the form from the stored answers and highlights what to fix", async () => {
    installFakeBackend();
    const profileId = await fillAndSubmit({ intent: "work", offer: "no_offer" });
    nav.push.mockReset();
    document.body.innerHTML = "";

    nav.search = new URLSearchParams({ from: profileId, fix: "offer_status" });
    const user = userEvent.setup();
    render(<IntakeScreen />);
    expect(await screen.findByRole("heading", { name: "Update your answers" })).toBeInTheDocument();
    expect(screen.getByLabelText(/Job title/)).toHaveValue("Software Engineer");
    expect(screen.getByText("Please update this answer")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(/Job offer status/), "have_offer");
    await user.click(screen.getByRole("button", { name: /See my visa results/ }));
    await waitFor(() => expect(nav.push).toHaveBeenCalledWith("/results/profile-2"));

    openResults("profile-2");
    expect(await screen.findByTestId("match-banner")).toHaveTextContent("H-1B");
  });
});

describe("employer can't sponsor an H-1B", () => {
  it("asks about sponsorship only with an offer, sends it, and shows other visas instead of H-1B", async () => {
    const { profiles } = installFakeBackend();
    const profileId = await fillAndSubmit({ intent: "work", sponsor: "no" });
    expect(profiles.get(profileId)?.h1b_sponsor).toBe("no");
    openResults(profileId);

    const panel = await screen.findByTestId("no-match");
    expect(panel).toHaveTextContent(/can only be filed by your employer/);
    expect(screen.queryByTestId("match-banner")).not.toBeInTheDocument();
    const suggestions = screen.getByTestId("suggestions");
    expect(within(suggestions).getAllByTestId("suggestion")).toHaveLength(2);
    expect(suggestions).toHaveTextContent("L-1A");
    expect(suggestions).toHaveTextContent("Only if your employer will sponsor a green card.");
    expect(within(suggestions).getByRole("link", { name: "EB-3 - USCIS" })).toHaveAttribute("href", "https://www.uscis.gov/eb-3");
    expect(within(suggestions).getByRole("link", { name: /See every U.S. visa/ })).toHaveAttribute("href", "/visas");
  });

  it("leaves sponsorship out of the payload when there is no offer", async () => {
    const { profiles } = installFakeBackend();
    const user = userEvent.setup();
    render(<IntakeScreen />);
    await user.click(await screen.findByRole("radio", { name: /Work/ }));
    await user.selectOptions(screen.getByLabelText(/Job offer status/), "no_offer");
    expect(screen.queryByLabelText(/sponsor an H-1B/)).not.toBeInTheDocument();
    expect(profiles.size).toBe(0);
  });
});

describe("loading and API errors", () => {
  it("shows an error with retry when matching fails, and recovers", async () => {
    const backend = installFakeBackend({ match: 500 });
    const profileId = await fillAndSubmit({ intent: "study" });
    openResults(profileId);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("We couldn't load your results");
    expect(screen.getByTestId("disclaimer")).toBeInTheDocument();

    backend.heal();
    await userEvent.setup().click(within(alert).getByRole("button", { name: /Try again/ }));
    expect(await screen.findByTestId("match-banner")).toHaveTextContent("F-1");
  });

  it("shows an error when the requirements lookup fails", async () => {
    installFakeBackend({ requirements: 503 });
    const profileId = await fillAndSubmit({ intent: "study" });
    openResults(profileId);
    expect(await screen.findByRole("alert")).toHaveTextContent("Requirements service unavailable");
  });

  it("explains when the server can't be reached", async () => {
    installFakeBackend({ match: "network" });
    const profileId = await fillAndSubmit({ intent: "study" });
    openResults(profileId);
    expect(await screen.findByRole("alert")).toHaveTextContent(/Could not reach the server/);
  });

  it("sends unknown profile IDs back to the form without a retry button", async () => {
    installFakeBackend();
    openResults("does-not-exist");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/couldn't find those answers/);
    expect(within(alert).queryByRole("button", { name: /Try again/ })).not.toBeInTheDocument();
    expect(within(alert).getByRole("link", { name: /Back to the form/ })).toHaveAttribute("href", "/intake");
  });
});

describe("checklist progress (post-Sprint 5)", () => {
  it("ticks documents and steps off and remembers them in this browser", async () => {
    localStorage.clear();
    installFakeBackend();
    const profileId = await fillAndSubmit({ intent: "work" });
    openResults(profileId);
    await screen.findByTestId("match-banner");
    const progress = screen.getByTestId("progress");
    expect(progress).toHaveTextContent(/^0 of \d+ documents and steps done$/);
    const boxes = screen.getAllByRole("checkbox");
    await userEvent.setup().click(boxes[0]);
    expect(boxes[0]).toHaveAttribute("aria-checked", "true");
    expect(progress).toHaveTextContent(/^1 of/);
    expect(JSON.parse(localStorage.getItem("visapath-checklist-H-1B") ?? "[]")).toHaveLength(1);
    // Eligibility items aren't tasks, so they have no checkbox.
    expect(within(screen.getByRole("region", { name: "Eligibility" })).queryByRole("checkbox")).not.toBeInTheDocument();
  });
});
