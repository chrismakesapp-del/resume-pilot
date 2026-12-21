import { defineConfig } from "wxt";

export default defineConfig({
  extensionApi: "chrome",
  modules: ["@wxt-dev/module-react"],
  manifest: {
    name: "ResumePilot AI",
    description:
      "Extract job descriptions, generate factual ATS-friendly tailored resumes, and upload directly to job applications.",
    version: "1.0.0",
    permissions: ["sidePanel", "storage", "activeTab", "tabs", "downloads", "scripting"],
    host_permissions: [
      "http://localhost:8000/*",
      "http://127.0.0.1:8000/*",
      "http://localhost:3000/*",
      "http://127.0.0.1:3000/*",
      "https://*/*",
      "http://*/*",
    ],
    action: {
      default_title: "Open ResumePilot AI Side Panel",
    },
    side_panel: {
      default_path: "sidepanel.html",
    },
  },
});
