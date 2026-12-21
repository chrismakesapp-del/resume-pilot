import { describe, expect, it } from "vitest";
import { applySelectedJobText } from "../src/lib/job-selection";
import type { ExtractedJobPayload } from "@resumepilot/shared-types";

const current: ExtractedJobPayload = {
  company_name: "Rippling Recruiting",
  original_title: "Jobs",
  normalized_title: "Jobs",
  source_platform: "generic",
  raw_description: "Original extracted description with enough text.",
  cleaned_description: "Original extracted description with enough text.",
  extraction_method: "semantic_generic",
  extraction_confidence: 0.4,
};

describe("Selected JD text re-extraction", () => {
  it("uses a short company selection to correct the company name", () => {
    const next = applySelectedJobText(current, "Shipium");
    expect(next.company_name).toBe("Shipium");
    expect(next.original_title).toBe("Jobs");
    expect(next.cleaned_description).toBe(current.cleaned_description);
  });

  it("uses a short role selection to correct the job title", () => {
    const next = applySelectedJobText(current, "Senior Data Scientist");
    expect(next.original_title).toBe("Senior Data Scientist");
    expect(next.company_name).toBe("Rippling Recruiting");
  });

  it("parses a selected title and company line", () => {
    const next = applySelectedJobText(current, "Senior Data Scientist at Shipium");
    expect(next.company_name).toBe("Shipium");
    expect(next.original_title).toBe("Senior Data Scientist");
  });

  it("treats a selected JD sentence as description text rather than a company name", () => {
    const selected = "Build forecasting models for logistics customers using Python and SQL.";
    const next = applySelectedJobText(current, selected, {
      company_name: "Shipium",
      original_title: "Senior Data Scientist",
      cleaned_description: selected,
      raw_description: selected,
    });
    expect(next.company_name).toBe("Shipium");
    expect(next.cleaned_description).toContain("forecasting models");
  });

  it("replaces the job description when a longer JD block is selected", () => {
    const selected = "Shipium\nSenior Data Scientist\nBuild forecasting models for logistics customers using Python and SQL.";
    const next = applySelectedJobText(current, selected, {
      company_name: "Shipium",
      original_title: "Senior Data Scientist",
      cleaned_description: selected,
      raw_description: selected,
    });
    expect(next.company_name).toBe("Shipium");
    expect(next.original_title).toBe("Senior Data Scientist");
    expect(next.cleaned_description).toContain("forecasting models");
  });

  it("keeps the extracted title when the selected exact JD starts with a long sentence", () => {
    const selected =
      "Ready to do the most impactful work of your career? Coinbase is building the future of finance for people, institutions, and their agents.";
    const next = applySelectedJobText(
      {
        ...current,
        company_name: "Coinbase",
        original_title: "Forward Deployed Engineer, Finance",
        normalized_title: "Forward Deployed Engineer, Finance",
      },
      selected,
      {
        company_name: "Coinbase",
        original_title: selected,
        cleaned_description: selected,
        raw_description: selected,
      }
    );
    expect(next.original_title).toBe("Forward Deployed Engineer, Finance");
    expect(next.cleaned_description).toContain("future of finance");
  });

  it("keeps compensation and work environment when the selected JD excerpt omits the header", () => {
    const selected = "Embed with FP&A leadership to surface automation opportunities across treasury workflows.";
    const next = applySelectedJobText(
      {
        ...current,
        company_name: "Coinbase",
        original_title: "Forward Deployed Engineer, Finance",
        salary_range: "$218,025—$256,500 USD",
        work_mode: "remote",
        location: "USA",
      },
      selected,
      {
        company_name: "Coinbase",
        original_title: "Forward Deployed Engineer, Finance",
        cleaned_description: selected,
        raw_description: selected,
      }
    );
    expect(next.salary_range).toBe("$218,025—$256,500 USD");
    expect(next.work_mode).toBe("remote");
    expect(next.location).toBe("USA");
  });
});
