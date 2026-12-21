import { beforeEach, describe, expect, it, vi } from "vitest";
import { ensurePageAccess, getActiveBrowserTab, originToMatchPattern, sendPageMessage } from "../src/lib/page-access";

describe("Extension page access helpers", () => {
  it("builds Chrome match patterns without ports or paths", () => {
    expect(originToMatchPattern("https://boards.greenhouse.io/acme/jobs/123?utm=1")).toBe(
      "https://boards.greenhouse.io/*"
    );
    expect(originToMatchPattern("http://localhost:3000/jobs/demo")).toBe("http://localhost/*");
  });

  it("rejects non-http pages", () => {
    expect(() => originToMatchPattern("chrome://extensions")).toThrow(/http/);
  });
});

describe("Active tab resolution for the side panel", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
  });

  it("finds the last focused tab even when currentWindow returns nothing", async () => {
    const chromeMock = {
      tabs: {
        query: vi.fn(async (query: chrome.tabs.QueryInfo) => {
          if (query.lastFocusedWindow) {
            return [{ id: 42, url: "https://boards.greenhouse.io/acme/jobs/1" }];
          }
          return [];
        }),
        get: vi.fn(),
        sendMessage: vi.fn(),
      },
      windows: {
        getLastFocused: vi.fn(),
      },
      permissions: {
        contains: vi.fn(async () => true),
        request: vi.fn(async () => true),
      },
      scripting: {
        executeScript: vi.fn(),
      },
    };
    vi.stubGlobal("chrome", chromeMock);

    const tab = await getActiveBrowserTab();
    expect(tab.id).toBe(42);
    expect(tab.url).toContain("greenhouse.io");
  });

  it("reads the current job tab without showing a host-permission prompt", async () => {
    const chromeMock = {
      tabs: {
        query: vi.fn(async () => [{ id: 7, url: "https://jobs.lever.co/acme/123" }]),
        get: vi.fn(async () => ({ id: 7, url: "https://jobs.lever.co/acme/123" })),
        sendMessage: vi.fn(async () => ({ ok: true })),
      },
      windows: {
        getLastFocused: vi.fn(async () => ({ tabs: [] })),
      },
      permissions: {
        contains: vi.fn(async () => true),
        request: vi.fn(async () => true),
      },
      scripting: {
        executeScript: vi.fn(),
      },
    };
    vi.stubGlobal("chrome", chromeMock);

    const tab = await ensurePageAccess();
    expect(chromeMock.permissions.request).not.toHaveBeenCalled();
    expect(tab.url).toBe("https://jobs.lever.co/acme/123");
  });

  it("reconnects after an extension reload leaves a stale content script", async () => {
    const sendMessage = vi
      .fn()
      .mockRejectedValueOnce(new Error("Could not establish connection. Receiving end does not exist."))
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce({ ok: true, job: { original_title: "Engineer" } });
    const chromeMock = {
      tabs: {
        query: vi.fn(async () => [{ id: 9, url: "https://example.myworkdayjobs.com/job/1" }]),
        get: vi.fn(async () => ({ id: 9, url: "https://example.myworkdayjobs.com/job/1" })),
        sendMessage,
      },
      windows: {
        getLastFocused: vi.fn(async () => ({ tabs: [] })),
      },
      scripting: {
        executeScript: vi.fn(async () => []),
      },
    };
    vi.stubGlobal("chrome", chromeMock);

    const tab = await ensurePageAccess();
    expect(chromeMock.scripting.executeScript).toHaveBeenCalledTimes(1);
    const extracted = await sendPageMessage(tab.id, { type: "EXTRACT_JOB_FROM_PAGE" });
    expect(extracted).toEqual({ ok: true, job: { original_title: "Engineer" } });
  });

  it("reinjects when a stale content script throws Extension context invalidated", async () => {
    const sendMessage = vi
      .fn()
      .mockRejectedValueOnce(new Error("Extension context invalidated."))
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce({ ok: true, job: { original_title: "Engineer" } });
    const chromeMock = {
      tabs: {
        query: vi.fn(async () => [{ id: 11, url: "https://jobs.ashbyhq.com/acme/123" }]),
        get: vi.fn(async () => ({ id: 11, url: "https://jobs.ashbyhq.com/acme/123" })),
        sendMessage,
      },
      windows: {
        getLastFocused: vi.fn(async () => ({ tabs: [] })),
      },
      scripting: {
        executeScript: vi.fn(async () => []),
      },
    };
    vi.stubGlobal("chrome", chromeMock);

    const tab = await ensurePageAccess();
    expect(chromeMock.scripting.executeScript).toHaveBeenCalledTimes(1);
    const extracted = await sendPageMessage(tab.id, { type: "EXTRACT_JOB_FROM_PAGE" });
    expect(extracted).toEqual({ ok: true, job: { original_title: "Engineer" } });
  });

  it("does not inject the page script into Gmail", async () => {
    const chromeMock = {
      tabs: {
        query: vi.fn(async () => [{ id: 12, url: "https://mail.google.com/mail/u/0/#inbox" }]),
        get: vi.fn(async () => ({ id: 12, url: "https://mail.google.com/mail/u/0/#inbox" })),
        sendMessage: vi.fn(),
      },
      windows: {
        getLastFocused: vi.fn(async () => ({ tabs: [] })),
      },
      scripting: {
        executeScript: vi.fn(async () => []),
      },
    };
    vi.stubGlobal("chrome", chromeMock);

    await expect(ensurePageAccess()).rejects.toThrow(/job posting page/i);
    expect(chromeMock.scripting.executeScript).not.toHaveBeenCalled();
  });
});
