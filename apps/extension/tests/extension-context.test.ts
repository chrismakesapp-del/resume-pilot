import { describe, expect, it, vi } from "vitest";
import {
  getExtensionRuntimeId,
  installInvalidatedContextGuard,
  installSafeRuntimeAccess,
  isDisconnectedExtensionError,
  isExtensionContextAlive,
  safeSendResponse,
} from "../src/lib/extension-context";
import { highlightUploadTarget } from "../src/upload/uploader";

describe("Extension context helpers", () => {
  it("treats a thrown runtime.id access as an invalidated context", () => {
    vi.stubGlobal("chrome", {
      runtime: {
        get id() {
          throw new Error("Extension context invalidated.");
        },
      },
    });
    expect(getExtensionRuntimeId()).toBeNull();
    expect(isExtensionContextAlive()).toBe(false);
  });

  it("recognizes disconnected page and reload errors", () => {
    expect(isDisconnectedExtensionError(new Error("Extension context invalidated."))).toBe(true);
    expect(isDisconnectedExtensionError(new Error("Could not establish connection. Receiving end does not exist."))).toBe(
      true
    );
    expect(isDisconnectedExtensionError(new Error("Network down"))).toBe(false);
  });

  it("returns undefined instead of throwing after the runtime id getter dies", () => {
    const runtime = {
      get id() {
        throw new Error("Extension context invalidated.");
      },
    };
    vi.stubGlobal("chrome", { runtime });
    installSafeRuntimeAccess();
    expect(chrome.runtime.id).toBeUndefined();
    expect(getExtensionRuntimeId()).toBeNull();
  });

  it("swallows Extension context invalidated errors from a stale content script", () => {
    installInvalidatedContextGuard();
    const event = new ErrorEvent("error", {
      message: "Extension context invalidated.",
      cancelable: true,
    });
    window.dispatchEvent(event);
    expect(event.defaultPrevented).toBe(true);
  });

  it("does not throw when sendResponse runs after the context dies", () => {
    vi.stubGlobal("chrome", {
      runtime: {
        get id() {
          throw new Error("Extension context invalidated.");
        },
      },
    });
    expect(() => safeSendResponse(() => {
      throw new Error("Extension context invalidated.");
    }, { ok: true })).not.toThrow();
  });
});

describe("Upload highlighting", () => {
  it("does not throw if the target node is detached", () => {
    const input = document.createElement("input");
    expect(() =>
      highlightUploadTarget({
        element: input,
        kind: "file_input",
        adapterName: "test",
        platform: "generic",
        confidence: 1,
        labelText: "Resume",
        frameOrigin: "top",
      })
    ).not.toThrow();
  });
});
