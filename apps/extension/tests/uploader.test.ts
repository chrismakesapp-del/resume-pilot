import { describe, expect, it } from "vitest";
import { detectResumeUploadTarget } from "../src/upload/detector";
import { executeResumeUpload } from "../src/upload/uploader";

function makeDoc(html: string): Document {
  return new DOMParser().parseFromString(html, "text/html");
}

describe("Automatic Resume Upload Detector & Verifier", () => {
  it("selects resume file input and explicitly ignores cover letter and passport ID inputs", () => {
    const doc = makeDoc(`
      <html><body>
        <form>
          <div>
            <label for="cover_letter">Upload Cover Letter</label>
            <input id="cover_letter" name="cover_letter" type="file" accept=".pdf" />
          </div>
          <div>
            <label for="passport_id">Government ID / Passport</label>
            <input id="passport_id" name="id_document" type="file" accept=".pdf,.png" />
          </div>
          <div>
            <label for="resume">Resume / CV *</label>
            <input id="resume" name="resume" type="file" accept=".pdf,.docx" />
          </div>
        </form>
      </body></html>
    `);

    const target = detectResumeUploadTarget(doc, "https://boards.greenhouse.io/helios/jobs/9842");
    expect(target).not.toBeNull();
    expect(target?.kind).toBe("file_input");
    expect((target?.element as HTMLInputElement).id).toBe("resume");
  });

  it("refuses to target cover-letter-only forms and falls back honestly", async () => {
    const doc = makeDoc(`
      <html><body>
        <form>
          <label for="cover">Cover Letter Only</label>
          <input id="cover" name="cover_letter" type="file" />
        </form>
      </body></html>
    `);

    const target = detectResumeUploadTarget(doc, "https://careers.example.com/apply");
    expect(target).toBeNull();

    const result = await executeResumeUpload(
      doc,
      "https://careers.example.com/apply",
      new Uint8Array([37, 80, 68, 70]),
      "Alex_Rivera_Example_Role_2026-12-18_v01.pdf"
    );
    expect(result.status).toBe("manual_fallback");
    expect(result.targetFound).toBe(false);
  });
});
