import { describe, expect, it } from "vitest";
import { ApplicationStatusSchema, StructuredResumeSchema } from "@resumepilot/shared-types";
import { STATUS_META, matchScoreColor } from "@resumepilot/ui";

describe("Shared Types & UI Utilities", () => {
  it("validates a complete structured resume schema", () => {
    const parsed = StructuredResumeSchema.parse({
      identity: {
        full_name: "Alex Rivera",
        email: "alex@example.com",
      },
      headline: "Senior AI Platform Engineer",
      skill_categories: [{ category: "Languages", skills: ["Python", "TypeScript"] }],
      experience: [
        {
          company: "Nimbus Cloud",
          title: "Senior Engineer",
          start_date: "Jan 2022",
          end_date: "Present",
          bullets: ["Built FastAPI services."],
          projects: [],
        },
      ],
    });
    expect(parsed.identity.full_name).toBe("Alex Rivera");
    expect(parsed.experience).toHaveLength(1);
  });

  it("maps every application status to UI metadata", () => {
    for (const status of ApplicationStatusSchema.options) {
      expect(STATUS_META[status]).toBeDefined();
      expect(STATUS_META[status].label.length).toBeGreaterThan(0);
    }
    expect(matchScoreColor(88)).toContain("emerald");
    expect(matchScoreColor(65)).toContain("amber");
    expect(matchScoreColor(40)).toContain("rose");
  });
});
