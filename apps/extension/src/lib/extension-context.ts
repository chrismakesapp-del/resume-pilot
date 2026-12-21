export function getExtensionRuntimeId(): string | null {
  try {
    return chrome.runtime?.id || null;
  } catch {
    return null;
  }
}

export function installSafeRuntimeAccess(): void {
  const marker = globalThis as typeof globalThis & { __resumePilotSafeRuntime?: boolean };
  if (marker.__resumePilotSafeRuntime) return;
  marker.__resumePilotSafeRuntime = true;

  const patchRuntimeId = (runtime: typeof chrome.runtime | undefined) => {
    if (!runtime) return;
    try {
      const proto = Object.getPrototypeOf(runtime);
      const descriptor =
        Object.getOwnPropertyDescriptor(runtime, "id") ||
        (proto ? Object.getOwnPropertyDescriptor(proto, "id") : undefined);
      Object.defineProperty(runtime, "id", {
        configurable: true,
        enumerable: true,
        get() {
          try {
            if (descriptor?.get) return descriptor.get.call(runtime);
            if (descriptor && "value" in descriptor) return descriptor.value;
            return undefined;
          } catch {
            return undefined;
          }
        },
      });
    } catch {
      // Chrome can freeze runtime; callers still guard their own access.
    }
  };

  try {
    patchRuntimeId(chrome.runtime);
  } catch {
    // The content script may already have lost its extension context.
  }
}

function isInvalidatedContextMessage(message: string): boolean {
  return /Extension context invalidated/i.test(message);
}

export function installInvalidatedContextGuard(): void {
  const marker = window as Window & { __resumePilotInvalidationGuard?: boolean };
  if (marker.__resumePilotInvalidationGuard) return;
  marker.__resumePilotInvalidationGuard = true;

  window.addEventListener(
    "error",
    (event) => {
      const message = String(event.message || event.error || "");
      if (!isInvalidatedContextMessage(message)) return;
      event.preventDefault();
      event.stopImmediatePropagation();
    },
    true
  );

  window.addEventListener("unhandledrejection", (event) => {
    const reason = event.reason;
    const message = reason instanceof Error ? reason.message : String(reason || "");
    if (!isInvalidatedContextMessage(message)) return;
    event.preventDefault();
  });
}

export function isExtensionContextAlive(): boolean {
  return Boolean(getExtensionRuntimeId());
}

export function isDisconnectedExtensionError(err: unknown): boolean {
  const message = err instanceof Error ? err.message : String(err || "");
  return /Receiving end does not exist|Extension context invalidated|message port closed|Could not establish connection|The message port closed before a response was received/i.test(
    message
  );
}

export function safeSendResponse(
  sendResponse: ((response?: unknown) => void) | undefined,
  payload: unknown
): void {
  if (!sendResponse || !isExtensionContextAlive()) return;
  try {
    sendResponse(payload);
  } catch {
    // The page or side panel can disappear while extract/upload is still running.
  }
}

export async function sendExtensionMessage<T = unknown>(message: Record<string, unknown>): Promise<T> {
  try {
    return (await chrome.runtime.sendMessage(message)) as T;
  } catch (err) {
    if (isDisconnectedExtensionError(err)) {
      throw new Error("The extension was reloaded. Reopen the side panel and try again.");
    }
    throw err instanceof Error ? err : new Error(String(err));
  }
}
