#!/usr/bin/env node
/**
 * Fetches the live FastAPI OpenAPI schema and writes it to packages/shared-types/openapi.json
 * so frontend/extension schemas stay synchronized with backend REST endpoints.
 */
import fs from "node:fs";
import path from "node:path";

const apiUrl = process.env.OPENAPI_URL || "http://localhost:8000/openapi.json";
const outPath = path.resolve("packages/shared-types/openapi.json");

const resp = await fetch(apiUrl);
if (!resp.ok) {
  console.error(`Failed to fetch OpenAPI schema from ${apiUrl}: ${resp.status}`);
  process.exit(1);
}
const schema = await resp.json();
fs.writeFileSync(outPath, JSON.stringify(schema, null, 2) + "\n", "utf-8");
console.log(`Wrote OpenAPI schema snapshot to ${outPath}`);
