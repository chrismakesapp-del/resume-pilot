import { selectJobAdapter } from "../adapters/registry";
import type { DetectedUploadTarget } from "../adapters/types";

const FORBIDDEN_FIELD_PATTERN =
  /\b(cover[\s_-]?letter|transcript|passport|driver'?s?[\s_-]?license|photo|avatar|headshot|id[\s_-]?card|portfolio|writing[\s_-]?sample|reference|other[\s_-]?doc)\b/i;

const RESUME_POSITIVE_PATTERN =
  /\b(resume|cv|curriculum[\s_-]?vitae)\b/i;

function escapeCssSelector(val: string): string {
  if (typeof CSS !== "undefined" && typeof CSS.escape === "function") {
    return CSS.escape(val);
  }
  return val.replace(/([^\w-])/g, "\\$1");
}

function getAccessibleLabel(el: HTMLElement, doc: Document): string {
  const parts: string[] = [];
  if (el.id) {
    const label = doc.querySelector(`label[for="${escapeCssSelector(el.id)}"]`);
    if (label?.textContent) parts.push(label.textContent);
  }
  const parentLabel = el.closest("label");
  if (parentLabel?.textContent) parts.push(parentLabel.textContent);

  for (const attr of ["name", "id", "aria-label", "placeholder", "data-automation-id", "data-testid", "accept"]) {
    const val = el.getAttribute(attr);
    if (val) parts.push(val);
  }
  const container = el.closest("fieldset, .field, .form-group, section, div");
  if (container) {
    const heading = container.querySelector("label, legend, h2, h3, h4, span");
    if (heading?.textContent) parts.push(heading.textContent.slice(0, 120));
  }
  return parts.join(" ").replace(/\s+/g, " ").trim();
}

function collectDocuments(rootDoc: Document): Array<{ doc: Document; origin: string }> {
  const docs: Array<{ doc: Document; origin: string }> = [
    { doc: rootDoc, origin: rootDoc.location?.origin || "top" },
  ];
  const iframes = Array.from(rootDoc.querySelectorAll("iframe"));
  for (const frame of iframes) {
    try {
      if (frame.contentDocument) {
        docs.push({
          doc: frame.contentDocument,
          origin: frame.contentWindow?.location.origin || "same-origin-iframe",
        });
      }
    } catch {
      // Respect cross-origin iframe security boundaries
    }
  }
  return docs;
}

/**
 * Strictly locate a resume-specific file input or drag-and-drop dropzone.
 * Never returns a cover letter, ID document, photo, or unrelated file input.
 */
export function detectResumeUploadTarget(
  rootDoc: Document,
  rawUrl: string
): DetectedUploadTarget | null {
  const url = new URL(rawUrl);
  const adapter = selectJobAdapter(url, rootDoc);
  const documents = collectDocuments(rootDoc);

  // 1. Try site-specific resume selectors first (still validating against forbidden labels)
  if (adapter.resumeInputSelectors?.length) {
    for (const { doc, origin } of documents) {
      for (const selector of adapter.resumeInputSelectors) {
        const candidates = Array.from(doc.querySelectorAll<HTMLInputElement>(selector));
        for (const input of candidates) {
          if (input.disabled) continue;
          const label = getAccessibleLabel(input, doc);
          if (FORBIDDEN_FIELD_PATTERN.test(label) && !RESUME_POSITIVE_PATTERN.test(label)) {
            continue;
          }
          return {
            element: input,
            kind: "file_input",
            adapterName: `${adapter.id}_upload`,
            platform: adapter.platform,
            confidence: 0.95,
            labelText: label || selector,
            frameOrigin: origin,
          };
        }
      }
    }
  }

  // 2. Score all file inputs across top document and authorized same-origin iframes
  let bestTarget: DetectedUploadTarget | null = null;
  for (const { doc, origin } of documents) {
    const inputs = Array.from(doc.querySelectorAll<HTMLInputElement>('input[type="file"]'));
    for (const input of inputs) {
      if (input.disabled) continue;
      const label = getAccessibleLabel(input, doc);
      if (FORBIDDEN_FIELD_PATTERN.test(label) && !RESUME_POSITIVE_PATTERN.test(label)) {
        continue;
      }

      let score = 0.0;
      if (RESUME_POSITIVE_PATTERN.test(label)) score += 0.8;
      const accept = (input.getAttribute("accept") || "").toLowerCase();
      if (accept.includes("pdf") || accept.includes("doc")) score += 0.15;
      if (inputs.length === 1 && !FORBIDDEN_FIELD_PATTERN.test(label)) score += 0.35;

      if (score >= 0.5 && (!bestTarget || score > bestTarget.confidence)) {
        bestTarget = {
          element: input,
          kind: "file_input",
          adapterName: `${adapter.id}_generic_input`,
          platform: adapter.platform,
          confidence: Math.min(0.95, score),
          labelText: label || "file input",
          frameOrigin: origin,
        };
      }
    }

    // 3. Fallback: Detect resume drag-and-drop dropzone
    if (!bestTarget) {
      const dropzones = Array.from(
        doc.querySelectorAll<HTMLElement>('[data-automation-id*="drop"], [class*="dropzone"], [role="button"]')
      );
      for (const dz of dropzones) {
        const label = getAccessibleLabel(dz, doc) + " " + (dz.textContent || "").slice(0, 120);
        if (RESUME_POSITIVE_PATTERN.test(label) && !FORBIDDEN_FIELD_PATTERN.test(label)) {
          bestTarget = {
            element: dz,
            kind: "dropzone",
            adapterName: `${adapter.id}_dropzone`,
            platform: adapter.platform,
            confidence: 0.72,
            labelText: label.slice(0, 120),
            frameOrigin: origin,
          };
          break;
        }
      }
    }
  }

  return bestTarget;
}
