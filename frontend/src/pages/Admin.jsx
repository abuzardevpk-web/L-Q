import { useEffect, useState } from "react";
import { api } from "../api";

export default function Admin() {
  const [stats, setStats] = useState(null);
  const [users, setUsers] = useState([]);
  const [usage, setUsage] = useState([]);
  const [feedback, setFeedback] = useState([]);
  const [settings, setSettings] = useState({
    ai_provider_type: "ollama",
    online_ollama_base_url: "",
    online_ollama_model: "",
    online_ollama_api_key: "",
    has_online_api_key: false,
  });
  const [tab, setTab] = useState("stats");
  const [savedMsg, setSavedMsg] = useState("");

  async function load() {
    setStats(await api("/api/admin/stats"));
    setUsers(await api("/api/admin/users"));
    setUsage(await api("/api/admin/usage"));
    setFeedback(await api("/api/admin/feedback"));
    const s = await api("/api/admin/settings");
    setSettings({ ...s, online_ollama_api_key: "" });
  }

  useEffect(() => {
    load();
  }, []);

  async function patchUser(id, body) {
    await api(`/api/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(body) });
    load();
  }

  async function saveSettings(e) {
    e.preventDefault();
    setSavedMsg("");
    await api("/api/admin/settings", { method: "PUT", body: JSON.stringify(settings) });
    await load();
    setSavedMsg("Settings saved.");
  }

  return (
    <div className="space-y-6">
      <h1 className="font-display text-3xl text-gold">Administration</h1>
      <div className="flex gap-2">
        {["stats", "users", "usage", "feedback", "model"].map((t) => (
          <button key={t} className={tab === t ? "btn-gold capitalize" : "btn-ghost capitalize"} onClick={() => setTab(t)}>
            {t}
          </button>
        ))}
      </div>

      {tab === "stats" && stats && (
        <div className="grid gap-4 sm:grid-cols-3">
          {Object.entries(stats).map(([k, v]) => (
            <div key={k} className="card p-4">
              <p className="text-xs uppercase text-sage">{k.replaceAll("_", " ")}</p>
              <p className="font-display text-2xl">{v === null ? "—" : String(v)}</p>
            </div>
          ))}
        </div>
      )}

      {tab === "users" && (
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="text-sage">
              <th className="p-2">Name</th>
              <th>Email</th>
              <th>Role</th>
              <th>Active</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id} className="border-t border-white/10">
                <td className="p-2">{u.name}</td>
                <td>{u.email}</td>
                <td>{u.role}</td>
                <td>{u.is_active ? "yes" : "no"}</td>
                <td className="space-x-2">
                  <button className="btn-ghost py-1 text-xs" onClick={() => patchUser(u.id, { is_active: !u.is_active })}>
                    {u.is_active ? "Deactivate" : "Activate"}
                  </button>
                  <button
                    className="btn-ghost py-1 text-xs"
                    onClick={() => patchUser(u.id, { role: u.role === "admin" ? "student" : "admin" })}
                  >
                    Make {u.role === "admin" ? "student" : "admin"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {tab === "usage" && (
        <div className="card overflow-auto p-4 text-xs">
          <table className="w-full">
            <thead>
              <tr className="text-sage">
                <th className="p-2 text-left">When</th>
                <th>User</th>
                <th>Model</th>
                <th>Status</th>
                <th>Tokens</th>
              </tr>
            </thead>
            <tbody>
              {usage.map((r) => (
                <tr key={r.id} className="border-t border-white/10">
                  <td className="p-2">{r.created_at}</td>
                  <td>{r.user_id}</td>
                  <td>{r.model_name}</td>
                  <td>{r.status}</td>
                  <td>{r.tokens_used}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "feedback" && (
        <ul className="space-y-2">
          {feedback.map((f) => (
            <li key={f.id} className="card p-3 text-sm">
              Request {f.request_id}: {f.helpful ? "helpful" : "not helpful"} — {f.comment || "no comment"}
            </li>
          ))}
        </ul>
      )}

      {tab === "model" && (
        <form onSubmit={saveSettings} className="card max-w-xl space-y-4 p-6">
          <div>
            <h2 className="font-display text-xl text-gold">Default Online AI Provider</h2>
            <p className="text-xs text-paper/60 mt-0.5">
              Fallback online LLM used when a student has not added their own personal Agent API.
            </p>
          </div>
          {savedMsg && <p className="text-xs text-sage font-medium">{savedMsg}</p>}

          <div>
            <label className="block text-xs text-paper/70 mb-1">Provider Protocol</label>
            <select
              className="input text-xs"
              value={settings.ai_provider_type}
              onChange={(e) => setSettings({ ...settings, ai_provider_type: e.target.value })}
            >
              <option value="ollama">Online Ollama Cloud (/api/chat)</option>
              <option value="openai">OpenAI-Compatible (OpenAI, Groq, OpenRouter, DeepSeek)</option>
              <option value="gemini">Google Gemini API</option>
              <option value="anthropic">Anthropic Claude API</option>
            </select>
          </div>

          <div>
            <label className="block text-xs text-paper/70 mb-1">Online Base URL (HTTPS)</label>
            <input
              className="input text-xs font-mono"
              value={settings.online_ollama_base_url}
              onChange={(e) => setSettings({ ...settings, online_ollama_base_url: e.target.value })}
            />
          </div>

          <div>
            <label className="block text-xs text-paper/70 mb-1">Model Name</label>
            <input
              className="input text-xs font-mono"
              value={settings.online_ollama_model}
              onChange={(e) => setSettings({ ...settings, online_ollama_model: e.target.value })}
            />
          </div>

          <div>
            <label className="block text-xs text-paper/70 mb-1">
              API Key {settings.has_online_api_key ? "(Saved — leave blank to keep)" : ""}
            </label>
            <input
              type="password"
              className="input text-xs font-mono"
              placeholder={settings.has_online_api_key ? "••••••••••••" : "Paste online LLM API key"}
              value={settings.online_ollama_api_key}
              onChange={(e) => setSettings({ ...settings, online_ollama_api_key: e.target.value })}
            />
          </div>

          <button className="btn-gold">Save configuration</button>
        </form>
      )}
    </div>
  );
}
