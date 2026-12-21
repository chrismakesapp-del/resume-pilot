import { describe, expect, it } from "vitest";
import { modelChoicesForProvider, providerDisplayName } from "../src/lib/ai-models";

describe("Extension AI model choices", () => {
  it("lists the selected provider models and keeps the current model", () => {
    const choices = modelChoicesForProvider({
      selected_provider: "openai",
      selected_model: "gpt-4o",
      available_providers: [
        { id: "openai", name: "OpenAI", models: ["gpt-4o", "gpt-4o-mini", "o3-mini"] },
        { id: "gemini", name: "Google Gemini", models: ["gemini-2.5-flash"] },
      ],
    });
    expect(choices.map((item) => item.slug)).toEqual(["gpt-4o", "gpt-4o-mini", "o3-mini"]);
    expect(providerDisplayName({ selected_provider: "openai", selected_model: "gpt-4o", available_providers: [{ id: "openai", name: "OpenAI" }] })).toBe(
      "OpenAI"
    );
  });

  it("uses ChatGPT plan model names when that provider is selected", () => {
    const choices = modelChoicesForProvider({
      selected_provider: "chatgpt",
      selected_model: "gpt-4o",
      chatgpt: {
        models: [
          { slug: "gpt-4o", display_name: "GPT-4o" },
          { slug: "gpt-5", display_name: "GPT-5" },
        ],
      },
      available_providers: [{ id: "chatgpt", name: "ChatGPT Plan", models: ["gpt-4o"] }],
    });
    expect(choices).toEqual([
      { slug: "gpt-4o", label: "GPT-4o" },
      { slug: "gpt-5", label: "GPT-5" },
    ]);
  });
});
