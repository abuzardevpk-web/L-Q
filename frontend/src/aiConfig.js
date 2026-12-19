const SELECTED_AGENT_KEY = "lqai_selected_agent_id";

export const PROVIDER_PRESETS = [
  {
    id: "ollama",
    label: "Ollama Cloud",
    provider_type: "ollama",
    base_url: "https://ollama.com",
    model: "qwen3-coder:480b-cloud",
    hint: "Use your Ollama Cloud API key from ollama.com",
  },
  {
    id: "groq",
    label: "Groq (Fast)",
    provider_type: "openai",
    base_url: "https://api.groq.com/openai/v1",
    model: "llama-3.3-70b-versatile",
    hint: "Ultra-fast inference via Groq OpenAI-compatible endpoint",
  },
  {
    id: "openrouter",
    label: "OpenRouter",
    provider_type: "openai",
    base_url: "https://openrouter.ai/api/v1",
    model: "qwen/qwen-2.5-coder-32b-instruct",
    hint: "Access 100+ models via OpenRouter API key",
  },
  {
    id: "gemini",
    label: "Google Gemini",
    provider_type: "gemini",
    base_url: "https://generativelanguage.googleapis.com/v1beta",
    model: "gemini-2.5-flash",
    hint: "Google AI Studio Gemini API key",
  },
  {
    id: "openai",
    label: "OpenAI",
    provider_type: "openai",
    base_url: "https://api.openai.com/v1",
    model: "gpt-4o-mini",
    hint: "Official OpenAI API key",
  },
  {
    id: "deepseek",
    label: "DeepSeek",
    provider_type: "openai",
    base_url: "https://api.deepseek.com/v1",
    model: "deepseek-chat",
    hint: "DeepSeek API key",
  },
  {
    id: "anthropic",
    label: "Anthropic Claude",
    provider_type: "anthropic",
    base_url: "https://api.anthropic.com/v1",
    model: "claude-3-5-haiku-latest",
    hint: "Anthropic Console API key",
  },
  {
    id: "custom",
    label: "Custom Online API",
    provider_type: "openai",
    base_url: "https://",
    model: "",
    hint: "Any HTTPS OpenAI-compatible, Ollama, Gemini, or Anthropic endpoint",
  },
];

export function getSelectedAgentId() {
  const val = localStorage.getItem(SELECTED_AGENT_KEY);
  return val ? Number(val) : null;
}

export function setSelectedAgentId(id) {
  if (id) localStorage.setItem(SELECTED_AGENT_KEY, String(id));
  else localStorage.removeItem(SELECTED_AGENT_KEY);
  window.dispatchEvent(new CustomEvent("lqai:agents-updated", { detail: { selectedAgentId: id || null } }));
}

export function notifyAgentsChanged() {
  window.dispatchEvent(new CustomEvent("lqai:agents-updated", { detail: { selectedAgentId: getSelectedAgentId() } }));
}
