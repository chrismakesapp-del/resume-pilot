import type { ExtractedJobPayload } from "@resumepilot/shared-types";

export interface JobExtractionAdapter {
  readonly id: string;
  readonly platform: string;
  matches(url: URL, doc: Document): boolean;
  extract(url: URL, doc: Document): Partial<ExtractedJobPayload>;
  resumeInputSelectors?: string[];
}

export interface DetectedUploadTarget {
  element: HTMLInputElement | HTMLElement;
  kind: "file_input" | "dropzone";
  adapterName: string;
  platform: string;
  confidence: number;
  labelText: string;
  frameOrigin: string;
}

export interface UploadExecutionResult {
  status: "verified" | "failed" | "manual_fallback";
  platform: string;
  adapterName: string;
  verificationMethod: string;
  message: string;
  targetFound: boolean;
  details: Record<string, unknown>;
}
