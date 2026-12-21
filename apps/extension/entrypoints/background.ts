import { defineBackground } from "wxt/sandbox";
import { getExtensionPrefs, getSessionAuth } from "../src/lib/api";

export default defineBackground(() => {
  // Open persistent Chrome Side Panel when clicking extension toolbar action
  chrome.sidePanel?.setPanelBehavior?.({ openPanelOnActionClick: true }).catch(() => {});

  const reply = (sendResponse: (response?: unknown) => void, payload: unknown) => {
    try {
      sendResponse(payload);
    } catch {
      // The side panel may have closed before the background finished.
    }
  };

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message?.type === "FETCH_RESUME_PDF_BYTES") {
      (async () => {
        try {
          const prefs = await getExtensionPrefs();
          const auth = await getSessionAuth();
          if (!auth?.accessToken) {
            reply(sendResponse, { ok: false, error: "Not authenticated." });
            return;
          }
          const { tailoredResumeId, versionId } = message.payload as {
            tailoredResumeId: string;
            versionId?: string;
          };
          const qs = versionId ? `?version_id=${encodeURIComponent(versionId)}` : "";
          const resp = await fetch(
            `${prefs.apiBaseUrl}/tailored-resumes/${tailoredResumeId}/download${qs}`,
            { headers: { Authorization: `Bearer ${auth.accessToken}` } }
          );
          if (!resp.ok) {
            reply(sendResponse, { ok: false, error: `Failed to fetch PDF (${resp.status})` });
            return;
          }
          const buf = await resp.arrayBuffer();
          const filename = resp.headers.get("X-Resume-Filename") || "tailored_resume.pdf";
          reply(sendResponse, {
            ok: true,
            bytes: Array.from(new Uint8Array(buf)),
            filename,
          });
        } catch (err) {
          reply(sendResponse, { ok: false, error: String(err) });
        }
      })();
      return true;
    }

    if (message?.type === "DOWNLOAD_RESUME_PDF") {
      (async () => {
        try {
          const { bytes, filename } = message.payload as { bytes: number[]; filename: string };
          const uint8 = new Uint8Array(bytes);
          let binary = "";
          for (let i = 0; i < uint8.length; i++) {
            binary += String.fromCharCode(uint8[i]);
          }
          const dataUrl = `data:application/pdf;base64,${btoa(binary)}`;
          const downloadId = await chrome.downloads.download({
            url: dataUrl,
            filename,
            saveAs: false,
          });
          reply(sendResponse, { ok: true, downloadId });
        } catch (err) {
          reply(sendResponse, { ok: false, error: String(err) });
        }
      })();
      return true;
    }

    return false;
  });
});
