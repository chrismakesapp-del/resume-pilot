export interface AiProviderOption {
  id: string;
  name?: string;
  models?: string[];
}

export interface ChatGptModelOption {
  slug?: string;
  display_name?: string;
}

export interface AiSettingsPayload {
  selected_provider: string;
  selected_model: string;
  chatgpt?: { models?: ChatGptModelOption[] };
  available_providers?: AiProviderOption[];
}

export interface ModelChoice {
  slug: string;
  label: string;
}

export function modelChoicesForProvider(settings: AiSettingsPayload): ModelChoice[] {
  const provider = settings.available_providers?.find((item) => item.id === settings.selected_provider);
  const chatgptModels = settings.selected_provider === "chatgpt" ? settings.chatgpt?.models || [] : [];
  const slugs =
    settings.selected_provider === "chatgpt" && chatgptModels.length
      ? chatgptModels.map((item) => item.slug).filter((slug): slug is string => Boolean(slug))
      : provider?.models || [];
  const unique = [...new Set([settings.selected_model, ...slugs].filter(Boolean))];
  return unique.map((slug) => ({
    slug,
    label: chatgptModels.find((item) => item.slug === slug)?.display_name || slug,
  }));
}

export function providerDisplayName(settings: AiSettingsPayload): string {
  return (
    settings.available_providers?.find((item) => item.id === settings.selected_provider)?.name ||
    settings.selected_provider
  );
}
