import { isDisconnectedExtensionError } from "./extension-context";

export function originToMatchPattern(pageUrl: string): string {
  const parsed = new URL(pageUrl);
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new Error("Open a job posting in a regular http(s) browser tab.");
  }
  return `${parsed.protocol}//${parsed.hostname}/*`;
}

function isHttpTab(tab: chrome.tabs.Tab | undefined): tab is chrome.tabs.Tab & { id: number } {
  return Boolean(tab?.id);
}

async function queryActiveTab(): Promise<(chrome.tabs.Tab & { id: number }) | null> {
  const queries: chrome.tabs.QueryInfo[] = [
    { active: true, lastFocusedWindow: true },
    { active: true, currentWindow: true },
    { active: true, windowType: "normal" },
  ];

  for (const query of queries) {
    const tabs = await chrome.tabs.query(query);
    const withUrl = tabs.find((tab): tab is chrome.tabs.Tab & { id: number } => isHttpTab(tab) && Boolean(tab.url));
    const match = withUrl || tabs.find(isHttpTab);
    if (match) return match;
  }

  try {
    const focused = await chrome.windows.getLastFocused({ populate: true, windowTypes: ["normal"] });
    const match = focused.tabs?.find((tab): tab is chrome.tabs.Tab & { id: number } => Boolean(tab.active) && isHttpTab(tab));
    if (match) return match;
  } catch {
    // windows API may be unavailable in some extension contexts.
  }

  return null;
}

async function readTabUrl(tab: chrome.tabs.Tab & { id: number }): Promise<string | null> {
  if (tab.url) return tab.url;
  if (tab.pendingUrl) return tab.pendingUrl;
  try {
    const fresh = await chrome.tabs.get(tab.id);
    return fresh.url || fresh.pendingUrl || null;
  } catch {
    return null;
  }
}

async function ensureHostAccessForUrl(_pageUrl: string): Promise<void> {
  // Job-page access is granted by manifest host_permissions, so extract/upload
  // should not trigger a Chrome allow/deny prompt.
}

export async function getActiveBrowserTab(): Promise<chrome.tabs.Tab & { id: number; url: string }> {
  let tab = await queryActiveTab();
  if (!tab) {
    throw new Error("No active browser tab found. Focus the job posting tab and try again.");
  }

  let url = await readTabUrl(tab);
  if (!url) {
    tab = (await queryActiveTab()) || tab;
    url = await readTabUrl(tab);
  }

  if (!tab.id || !url) {
    throw new Error("Could not read the active tab URL. Reload the job posting and try again.");
  }

  return { ...tab, id: tab.id, url };
}

export async function ensurePageAccess(
  tab?: chrome.tabs.Tab
): Promise<chrome.tabs.Tab & { id: number; url: string }> {
  const activeTab = tab?.id ? ({ ...tab, id: tab.id } as chrome.tabs.Tab & { id: number }) : await getActiveBrowserTab();
  let url = ("url" in activeTab && activeTab.url) || (await readTabUrl(activeTab));

  if (!url) {
    url = await readTabUrl(activeTab);
  }
  if (!url) {
    throw new Error("Could not read the active tab URL. Reload the job posting and try again.");
  }
  if (url.startsWith("chrome://") || url.startsWith("chrome-extension://") || url.startsWith("edge://")) {
    throw new Error("Open a job posting page first, then extract or upload from that tab.");
  }
  if (isMailPage(url)) {
    throw new Error("Open the job posting page first, then extract or upload from that tab.");
  }

  await ensureHostAccessForUrl(url);

  if (await pingContentScript(activeTab.id)) {
    return { ...activeTab, id: activeTab.id, url };
  }

  await injectContentScript(activeTab.id);
  if (await waitForContentScript(activeTab.id)) {
    return { ...activeTab, id: activeTab.id, url };
  }

  throw new Error("Could not connect to this page. Reload the job posting tab and try again.");
}

async function pingContentScript(tabId: number): Promise<boolean> {
  try {
    const ping = await chrome.tabs.sendMessage(tabId, { type: "PING_RESUMEPILOT" });
    return Boolean(ping?.ok);
  } catch {
    return false;
  }
}

async function waitForContentScript(tabId: number): Promise<boolean> {
  for (let attempt = 0; attempt < 8; attempt += 1) {
    if (await pingContentScript(tabId)) return true;
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
  return false;
}

function isMailPage(pageUrl: string): boolean {
  try {
    const host = new URL(pageUrl).hostname.toLowerCase();
    return (
      host === "mail.google.com" ||
      host.endsWith(".mail.google.com") ||
      host === "outlook.live.com" ||
      host === "outlook.office.com"
    );
  } catch {
    return false;
  }
}

async function injectContentScript(tabId: number): Promise<void> {
  try {
    await chrome.scripting.executeScript({
      target: { tabId },
      files: ["page-script.js"],
    });
  } catch (err) {
    if (isDisconnectedExtensionError(err)) {
      throw new Error("The extension was reloaded. Reopen the side panel and try again.");
    }
    throw new Error("Could not connect to this page. Reload the job posting tab and try again.");
  }
}

export async function sendPageMessage<T = unknown>(
  tabId: number,
  message: Record<string, unknown>
): Promise<T> {
  try {
    const response = (await chrome.tabs.sendMessage(tabId, message)) as T;
    if (response !== undefined) return response;
  } catch (err) {
    if (!isDisconnectedExtensionError(err) && err instanceof Error && !/connect/i.test(err.message)) {
      throw err;
    }
  }

  await injectContentScript(tabId);
  if (!(await waitForContentScript(tabId))) {
    throw new Error("Could not connect to this page. Reload the job posting tab and try again.");
  }

  try {
    return (await chrome.tabs.sendMessage(tabId, message)) as T;
  } catch {
    throw new Error("Could not connect to this page. Reload the job posting tab and try again.");
  }
}
