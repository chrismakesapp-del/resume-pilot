import type { DetectedUploadTarget, UploadExecutionResult } from "../adapters/types";
import { detectResumeUploadTarget } from "./detector";

const HIGHLIGHT_CLASS = "resumepilot-upload-highlight";

export function highlightUploadTarget(target: DetectedUploadTarget): void {
  try {
    const el = target.element;
    const doc = el.ownerDocument;
    if (!doc?.documentElement) return;
    if (!doc.getElementById("resumepilot-highlight-style")) {
      const style = doc.createElement("style");
      style.id = "resumepilot-highlight-style";
      style.textContent = `.${HIGHLIGHT_CLASS}{outline:3px solid #2563eb !important;outline-offset:4px !important;box-shadow:0 0 0 6px rgba(37,99,235,.25) !important;border-radius:6px !important;}`;
      (doc.head || doc.documentElement).appendChild(style);
    }
    const visibleEl =
      el.offsetParent === null && el.parentElement ? el.parentElement : el;
    visibleEl.classList.add(HIGHLIGHT_CLASS);
    visibleEl.scrollIntoView?.({ behavior: "smooth", block: "center" });
    window.setTimeout(() => {
      try {
        visibleEl.classList.remove(HIGHLIGHT_CLASS);
      } catch {
        // The highlighted node may have been removed by the host page.
      }
    }, 8000);
  } catch {
    // Highlighting is best-effort and must never crash the content script.
  }
}

/**
 * Populate a resume file input or dropzone using supported browser DataTransfer APIs
 * and HONESTLY verify whether the target accepted the PDF file.
 * Never submits the application form.
 */
export async function executeResumeUpload(
  doc: Document,
  rawUrl: string,
  pdfBytes: Uint8Array,
  filename: string
): Promise<UploadExecutionResult> {
  const target = detectResumeUploadTarget(doc, rawUrl);
  if (!target) {
    return {
      status: "manual_fallback",
      platform: "generic",
      adapterName: "none",
      verificationMethod: "target_not_found",
      message:
        "No unambiguous resume upload field was detected on this page. Download the PDF and upload it manually.",
      targetFound: false,
      details: { reason: "no_resume_specific_input_detected" },
    };
  }

  const copy = new Uint8Array(pdfBytes.byteLength);
  copy.set(pdfBytes);
  const file = new File([copy], filename, { type: "application/pdf" });

  try {
    if (typeof DataTransfer === "undefined") {
      highlightUploadTarget(target);
      return {
        status: "manual_fallback",
        platform: target.platform,
        adapterName: target.adapterName,
        verificationMethod: "datatransfer_unavailable",
        message: "Programmatic file assignment is unavailable; highlighted upload field for manual upload.",
        targetFound: true,
        details: { label: target.labelText },
      };
    }

    const dt = new DataTransfer();
    dt.items.add(file);

    if (target.kind === "file_input") {
      const input = target.element as HTMLInputElement;
      try {
        input.files = dt.files;
      } catch {
        Object.defineProperty(input, "files", {
          value: dt.files,
          writable: false,
          configurable: true,
        });
      }

      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));

      // Wait briefly for framework handlers (React/Workday/Ashby) to process or reject the file
      await new Promise((r) => setTimeout(r, 250));

      const assignedFile = input.files && input.files.length > 0 ? input.files[0] : null;
      const fileMatched =
        assignedFile !== null &&
        assignedFile.name === filename &&
        assignedFile.size === file.size;

      const containerText = (input.closest("form, section, div")?.textContent || "").toLowerCase();
      const domShowsFilename = containerText.includes(filename.toLowerCase().replace(/\.pdf$/, ""));

      if (fileMatched) {
        return {
          status: "verified",
          platform: target.platform,
          adapterName: target.adapterName,
          verificationMethod: domShowsFilename
            ? "input_files_and_dom_filename"
            : "input_files_verified",
          message: `Resume '${filename}' attached to '${target.labelText}'. Review the form before submitting.`,
          targetFound: true,
          details: {
            assignedFileName: assignedFile.name,
            assignedFileSize: assignedFile.size,
            domShowsFilename,
            label: target.labelText,
          },
        };
      }

      highlightUploadTarget(target);
      return {
        status: "manual_fallback",
        platform: target.platform,
        adapterName: target.adapterName,
        verificationMethod: "input_files_rejected",
        message:
          "This website blocked programmatic file assignment. The upload field has been highlighted — use Download PDF and upload manually.",
        targetFound: true,
        details: { label: target.labelText },
      };
    }

    // Drag-and-drop dropzone path
    const dz = target.element;
    const dropEvent = new DragEvent("drop", {
      bubbles: true,
      cancelable: true,
      dataTransfer: dt,
    });
    dz.dispatchEvent(dropEvent);
    await new Promise((r) => setTimeout(r, 300));

    const domText = (dz.closest("form, section, div")?.textContent || "").toLowerCase();
    if (domText.includes(filename.toLowerCase().replace(/\.pdf$/, ""))) {
      return {
        status: "verified",
        platform: target.platform,
        adapterName: target.adapterName,
        verificationMethod: "dropzone_dom_filename_verified",
        message: `Resume '${filename}' verified in dropzone. Review the form before submitting.`,
        targetFound: true,
        details: { label: target.labelText },
      };
    }

    highlightUploadTarget(target);
    return {
      status: "manual_fallback",
      platform: target.platform,
      adapterName: target.adapterName,
      verificationMethod: "dropzone_unverified_manual_fallback",
      message:
        "This dropzone requires manual file selection. We highlighted the upload area — download and attach the PDF manually.",
      targetFound: true,
      details: { label: target.labelText },
    };
  } catch (err) {
    highlightUploadTarget(target);
    return {
      status: "failed",
      platform: target.platform,
      adapterName: target.adapterName,
      verificationMethod: "exception",
      message: `Upload could not be completed automatically: ${err instanceof Error ? err.message : String(err)}`,
      targetFound: true,
      details: { error: String(err) },
    };
  }
}
