import { defineUnlistedScript } from "wxt/sandbox";
import { extractJobFromPage } from "../src/adapters/registry";
import { detectResumeUploadTarget } from "../src/upload/detector";
import { executeResumeUpload, highlightUploadTarget } from "../src/upload/uploader";
import {
  getExtensionRuntimeId,
  isExtensionContextAlive,
  safeSendResponse,
} from "../src/lib/extension-context";

type ContentMarkerWindow = Window & {
  __resumePilotContentLoaded?: boolean;
  __resumePilotContentGeneration?: string;
  __resumePilotContentListener?: (
    message: { type?: string; payload?: unknown },
    sender: chrome.runtime.MessageSender,
    sendResponse: (response?: unknown) => void
  ) => boolean;
};

function startPageScript(): void {
  const generation = getExtensionRuntimeId();
  if (!generation) return;

  const marker = window as ContentMarkerWindow;
  if (marker.__resumePilotContentGeneration === generation) {
    return;
  }

  if (marker.__resumePilotContentListener) {
    try {
      chrome.runtime.onMessage.removeListener(marker.__resumePilotContentListener);
    } catch {
      // Previous listener belonged to an invalidated extension context.
    }
  }

  const listener = (
    message: { type?: string; payload?: unknown },
    _sender: chrome.runtime.MessageSender,
    sendResponse: (response?: unknown) => void
  ) => {
    try {
      if (!isExtensionContextAlive()) {
        return false;
      }

      if (message?.type === "PING_RESUMEPILOT") {
        safeSendResponse(sendResponse, { ok: true });
        return false;
      }

      if (message?.type === "EXTRACT_JOB_FROM_PAGE") {
        const selectedText = window.getSelection()?.toString() || "";
        if (selectedText.trim()) {
          window.getSelection()?.removeAllRanges();
        }
        extractJobFromPage(document, window.location.href)
          .then((job) => safeSendResponse(sendResponse, { ok: true, job, selectedText }))
          .catch((err) => safeSendResponse(sendResponse, { ok: false, error: String(err) }));
        return true;
      }

      if (message?.type === "UPLOAD_RESUME_TO_PAGE") {
        const { bytes, filename } = (message.payload || {}) as { bytes?: number[]; filename?: string };
        if (!bytes || !filename) {
          safeSendResponse(sendResponse, { ok: false, error: "Missing resume file for upload." });
          return false;
        }
        executeResumeUpload(document, window.location.href, new Uint8Array(bytes), filename)
          .then((result) =>
            safeSendResponse(sendResponse, { ok: true, result, pageUrl: window.location.href })
          )
          .catch((err) => safeSendResponse(sendResponse, { ok: false, error: String(err) }));
        return true;
      }

      if (message?.type === "HIGHLIGHT_RESUME_FIELD") {
        if (!isExtensionContextAlive()) return false;
        const target = detectResumeUploadTarget(document, window.location.href);
        if (target) {
          highlightUploadTarget(target);
          safeSendResponse(sendResponse, { ok: true, found: true, label: target.labelText });
        } else {
          safeSendResponse(sendResponse, { ok: true, found: false });
        }
        return false;
      }

      return false;
    } catch (err) {
      safeSendResponse(sendResponse, { ok: false, error: String(err) });
      return false;
    }
  };

  try {
    chrome.runtime.onMessage.addListener(listener);
  } catch {
    return;
  }

  marker.__resumePilotContentLoaded = true;
  marker.__resumePilotContentGeneration = generation;
  marker.__resumePilotContentListener = listener;
}

export default defineUnlistedScript(() => {
  try {
    startPageScript();
  } catch {
    // A reloaded extension leaves this page script behind until the tab is refreshed.
  }
});
