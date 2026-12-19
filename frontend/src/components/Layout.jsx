import { useEffect, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  PROVIDER_PRESETS,
  getSelectedAgentId,
  notifyAgentsChanged,
  setSelectedAgentId,
} from "../aiConfig";
import { api } from "../api";
import { useAuth } from "../auth";

const EMPTY_FORM = {
  id: null,
  presetId: "groq",
  name: "My Groq Agent",
  provider_type: "openai",
  base_url: "https://api.groq.com/openai/v1",
  model: "llama-3.3-70b-versatile",
  api_key: "",
  is_default: true,
};

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const student = user?.role === "student";

  const [aiHealth, setAiHealth] = useState(null);
  const [agents, setAgents] = useState([]);
  const [selectedAgentId, setLocalSelectedId] = useState(getSelectedAgentId);
  const [showModal, setShowModal] = useState(false);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [busy, setBusy] = useState(false);
  const [testResult, setTestResult] = useState(null);
  const [formError, setFormError] = useState("");

  async function refreshAll() {
    try {
      const [h, list] = await Promise.all([api("/api/health"), api("/api/agents")]);
      setAiHealth(h);
      setAgents(list);
      const curId = getSelectedAgentId();
      if (curId && !list.some((a) => a.id === curId)) {
        const def = list.find((a) => a.is_default) || list[0] || null;
        setSelectedAgentId(def ? def.id : null);
        setLocalSelectedId(def ? def.id : null);
      } else if (!curId && list.length) {
        const def = list.find((a) => a.is_default) || list[0];
        setSelectedAgentId(def.id);
        setLocalSelectedId(def.id);
      }
    } catch {
      // Ignore transient errors
    }
  }

  useEffect(() => {
    refreshAll();
    const onAgentsChange = (e) => {
      setLocalSelectedId(e.detail?.selectedAgentId || getSelectedAgentId());
      refreshAll();
    };
    const onOpenModal = (e) => {
      setShowModal(true);
      if (e.detail?.addNew) {
        startAdd();
      }
    };
    window.addEventListener("lqai:agents-updated", onAgentsChange);
    window.addEventListener("lqai:open-ai-modal", onOpenModal);
    return () => {
      window.removeEventListener("lqai:agents-updated", onAgentsChange);
      window.removeEventListener("lqai:open-ai-modal", onOpenModal);
    };
  }, []);

  function startAdd() {
    const p = PROVIDER_PRESETS[0];
    setForm({
      id: null,
      presetId: p.id,
      name: p.label,
      provider_type: p.provider_type,
      base_url: p.base_url,
      model: p.model,
      api_key: "",
      is_default: agents.length === 0,
    });
    setEditing(true);
    setTestResult(null);
    setFormError("");
  }

  function startEdit(agent) {
    setForm({
      id: agent.id,
      presetId: "custom",
      name: agent.name,
      provider_type: agent.provider_type,
      base_url: agent.base_url,
      model: agent.model,
      api_key: "",
      is_default: agent.is_default,
    });
    setEditing(true);
    setTestResult(null);
    setFormError("");
  }

  function applyPreset(presetId) {
    const p = PROVIDER_PRESETS.find((x) => x.id === presetId) || PROVIDER_PRESETS[0];
    setForm((prev) => ({
      ...prev,
      presetId: p.id,
      name: prev.id ? prev.name : p.label,
      provider_type: p.provider_type,
      base_url: p.base_url,
      model: p.model,
    }));
    setTestResult(null);
    setFormError("");
  }

  async function saveAgent(e) {
    e.preventDefault();
    setBusy(true);
    setFormError("");
    try {
      if (form.id) {
        const updated = await api(`/api/agents/${form.id}`, {
          method: "PUT",
          body: JSON.stringify({
            name: form.name,
            provider_type: form.provider_type,
            base_url: form.base_url,
            model: form.model,
            api_key: form.api_key || undefined,
            is_default: form.is_default,
          }),
        });
        if (updated.is_default) setSelectedAgentId(updated.id);
      } else {
        const created = await api("/api/agents", {
          method: "POST",
          body: JSON.stringify({
            name: form.name,
            provider_type: form.provider_type,
            base_url: form.base_url,
            model: form.model,
            api_key: form.api_key,
            is_default: form.is_default,
          }),
        });
        setSelectedAgentId(created.id);
      }
      setEditing(false);
      await refreshAll();
      notifyAgentsChanged();
    } catch (err) {
      setFormError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function testConnection() {
    setBusy(true);
    setTestResult(null);
    setFormError("");
    try {
      const payload =
        form.id && !form.api_key
          ? { agent_id: form.id }
          : {
              provider_type: form.provider_type,
              base_url: form.base_url,
              model: form.model,
              api_key: form.api_key,
            };
      const res = await api("/api/agents/test", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setTestResult(res);
    } catch (err) {
      setTestResult({ connected: false, message: err.message });
    } finally {
      setBusy(false);
    }
  }

  async function removeAgent(id) {
    await api(`/api/agents/${id}`, { method: "DELETE" });
    await refreshAll();
    notifyAgentsChanged();
  }

  async function chooseAgent(id) {
    setSelectedAgentId(id);
    setLocalSelectedId(id);
    await api(`/api/agents/${id}/default`, { method: "POST" });
    await refreshAll();
  }

  const activeAgent = agents.find((a) => a.id === selectedAgentId) || agents.find((a) => a.is_default) || null;
  const serverOnlineReady = Boolean(aiHealth?.online?.connected);
  const pillConnected = Boolean(activeAgent?.has_api_key || serverOnlineReady);

  return (
    <div className="min-h-screen text-paper">
      <header className="sticky top-0 z-20 border-b border-white/10 bg-[#080c14]/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3">
          <div className="flex items-center gap-4">
            <button className="flex items-center gap-2 text-left" onClick={() => navigate(student ? "/app" : "/admin")}>
              <span className="font-display text-2xl font-black tracking-tight text-transparent bg-clip-text bg-gradient-to-r from-sky-400 via-indigo-400 to-purple-400">
                L&Q AI
              </span>
              <span className="hidden sm:inline-block text-[10px] font-mono uppercase tracking-widest text-sky-400/80 border-l border-white/15 pl-2">
                Online IDE & Tutor
              </span>
            </button>

            <button
              onClick={() => {
                setEditing(false);
                setShowModal(true);
              }}
              className={`flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium border transition-colors ${
                pillConnected
                  ? "bg-sage/15 border-sage/40 text-sage hover:bg-sage/25"
                  : "bg-gold/15 border-gold/40 text-gold hover:bg-gold/25"
              }`}
              title="Manage or add Online AI Agent APIs"
            >
              <span className={`h-2 w-2 rounded-full ${pillConnected ? "bg-sage animate-pulse" : "bg-gold"}`} />
              <span>
                {activeAgent
                  ? `☁️ ${activeAgent.name} (${activeAgent.model})`
                  : serverOnlineReady
                  ? `☁️ Online: ${aiHealth.online.configured_model}`
                  : "☁️ Add AI Agent API"}
              </span>
            </button>
          </div>

          <nav className="flex items-center gap-4 text-sm">
            {student && (
              <>
                <NavLink to="/app" className="hover:text-gold transition-colors">
                  IDE Workspace
                </NavLink>
                <NavLink to="/dashboard" className="hover:text-gold transition-colors">
                  Progress
                </NavLink>
                <NavLink to="/history" className="hover:text-gold transition-colors">
                  History
                </NavLink>
              </>
            )}
            {user?.role === "admin" && (
              <NavLink to="/admin" className="hover:text-gold transition-colors">
                Admin
              </NavLink>
            )}
            <NavLink to="/profile" className="hover:text-gold transition-colors font-medium">
              {user?.name}
            </NavLink>
            <button
              className="btn-ghost py-1 px-3 text-xs"
              onClick={() => {
                logout();
                navigate("/");
              }}
            >
              Log out
            </button>
          </nav>
        </div>
      </header>

      {/* Online AI Agents Manager Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="card max-w-2xl w-full p-6 space-y-4 shadow-2xl border border-white/10 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <div>
                <h3 className="font-display text-xl text-gold">Online AI Agents & API Keys</h3>
                <p className="text-xs text-paper/60">
                  Add any Online LLM API (Ollama Cloud, Groq, OpenRouter, Gemini, OpenAI, DeepSeek, Anthropic).
                </p>
              </div>
              <button
                className="text-paper/60 hover:text-paper text-sm px-2 py-1"
                onClick={() => setShowModal(false)}
              >
                ✕
              </button>
            </div>

            {!editing ? (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs uppercase tracking-wider text-sage font-semibold">
                    Your Saved Online Agents ({agents.length})
                  </span>
                  <button className="btn-gold py-1.5 px-3 text-xs" onClick={startAdd}>
                    + Add New Agent API
                  </button>
                </div>

                {agents.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-white/15 bg-black/25 p-5 text-center space-y-2">
                    <p className="text-sm text-paper/80">No personal AI agents added yet.</p>
                    <p className="text-xs text-paper/55">
                      {serverOnlineReady
                        ? `Currently using server default: ${aiHealth.online.configured_model}.`
                        : "Add any online LLM API key (e.g. free Groq, Gemini, OpenRouter, or Ollama Cloud) to power AI tutoring."}
                    </p>
                    <button className="btn-gold py-1.5 px-4 text-xs mt-1" onClick={startAdd}>
                      Add Your First Agent
                    </button>
                  </div>
                ) : (
                  <ul className="space-y-2">
                    {agents.map((a) => {
                      const isActive = activeAgent?.id === a.id;
                      return (
                        <li
                          key={a.id}
                          className={`flex flex-wrap items-center justify-between gap-2 rounded-xl border p-3 transition-colors ${
                            isActive ? "border-gold/50 bg-gold/10" : "border-white/10 bg-black/25"
                          }`}
                        >
                          <div className="min-w-0">
                            <div className="flex items-center gap-2">
                              <span className="font-semibold text-sm text-paper">{a.name}</span>
                              <span className="rounded bg-white/10 px-1.5 py-0.5 text-[10px] font-mono uppercase text-gold">
                                {a.provider_type}
                              </span>
                              {isActive && (
                                <span className="rounded-full bg-sage/20 px-2 py-0.5 text-[10px] text-sage font-semibold">
                                  Active
                                </span>
                              )}
                            </div>
                            <div className="text-xs font-mono text-paper/65 truncate mt-0.5">
                              {a.model} · {a.base_url}
                            </div>
                            <div className="text-[11px] text-paper/50 mt-0.5">
                              Key: {a.has_api_key ? a.api_key_preview : "Missing"}
                            </div>
                          </div>
                          <div className="flex items-center gap-1.5">
                            {!isActive && (
                              <button className="btn-gold py-1 px-2.5 text-xs" onClick={() => chooseAgent(a.id)}>
                                Use
                              </button>
                            )}
                            <button className="btn-ghost py-1 px-2.5 text-xs" onClick={() => startEdit(a)}>
                              Edit
                            </button>
                            <button
                              className="btn-ghost py-1 px-2.5 text-xs text-clay hover:border-clay/40"
                              onClick={() => removeAgent(a.id)}
                            >
                              Delete
                            </button>
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            ) : (
              <form onSubmit={saveAgent} className="space-y-3">
                <div>
                  <label className="block text-xs text-paper/70 mb-1.5">Quick Provider Preset</label>
                  <div className="flex flex-wrap gap-1.5">
                    {PROVIDER_PRESETS.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => applyPreset(p.id)}
                        className={`rounded-lg px-2.5 py-1 text-xs border transition-colors ${
                          form.presetId === p.id
                            ? "border-gold bg-gold/20 text-gold font-semibold"
                            : "border-white/10 bg-black/25 text-paper/75 hover:bg-white/5"
                        }`}
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs text-paper/70 mb-1">Agent Name</label>
                    <input
                      className="input text-xs"
                      value={form.name}
                      onChange={(e) => setForm({ ...form, name: e.target.value })}
                      placeholder="e.g. Groq Llama-3 Tutor"
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-paper/70 mb-1">API Protocol</label>
                    <select
                      className="input text-xs"
                      value={form.provider_type}
                      onChange={(e) => setForm({ ...form, provider_type: e.target.value })}
                    >
                      <option value="openai">OpenAI-Compatible (OpenAI, Groq, OpenRouter, DeepSeek)</option>
                      <option value="ollama">Online Ollama Cloud (/api/chat)</option>
                      <option value="gemini">Google Gemini API</option>
                      <option value="anthropic">Anthropic Claude API</option>
                    </select>
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs text-paper/70 mb-1">Online Base URL (HTTPS)</label>
                    <input
                      className="input text-xs font-mono"
                      value={form.base_url}
                      onChange={(e) => setForm({ ...form, base_url: e.target.value })}
                      placeholder="https://api.groq.com/openai/v1"
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-paper/70 mb-1">Model Name</label>
                    <input
                      className="input text-xs font-mono"
                      value={form.model}
                      onChange={(e) => setForm({ ...form, model: e.target.value })}
                      placeholder="llama-3.3-70b-versatile"
                      required
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs text-paper/70 mb-1">
                    API Key {form.id ? "(leave blank to keep existing key)" : ""}
                  </label>
                  <input
                    type="password"
                    className="input text-xs font-mono"
                    value={form.api_key}
                    onChange={(e) => setForm({ ...form, api_key: e.target.value })}
                    placeholder={form.id ? "••••••••••••" : "Paste your API key"}
                    required={!form.id}
                  />
                </div>

                <label className="flex items-center gap-2 text-xs text-paper/80">
                  <input
                    type="checkbox"
                    checked={form.is_default}
                    onChange={(e) => setForm({ ...form, is_default: e.target.checked })}
                  />
                  Set as my active default AI agent
                </label>

                {formError && <p className="text-xs text-clay bg-clay/10 p-2 rounded-lg">{formError}</p>}

                {testResult && (
                  <div
                    className={`rounded-lg p-2.5 text-xs border ${
                      testResult.connected
                        ? "bg-sage/10 border-sage/30 text-sage"
                        : "bg-clay/10 border-clay/30 text-clay"
                    }`}
                  >
                    {testResult.connected
                      ? `✓ Connected! (${testResult.models?.length || 1} model(s) accessible)`
                      : `✕ Connection failed: ${testResult.message || "Check URL, model, and API key"}`}
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-white/10">
                  <button type="button" className="btn-ghost text-xs py-1.5 px-3" disabled={busy} onClick={testConnection}>
                    {busy ? "Testing…" : "Test Connection"}
                  </button>
                  <div className="flex gap-2">
                    <button type="button" className="btn-ghost text-xs py-1.5 px-3" onClick={() => setEditing(false)}>
                      Cancel
                    </button>
                    <button type="submit" className="btn-gold text-xs py-1.5 px-4" disabled={busy}>
                      {busy ? "Saving…" : "Save Agent"}
                    </button>
                  </div>
                </div>
              </form>
            )}

            {!editing && (
              <div className="flex justify-end pt-2 border-t border-white/10">
                <button className="btn-gold py-1.5 px-5 text-xs" onClick={() => setShowModal(false)}>
                  Done
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      <main className="mx-auto max-w-7xl px-4 py-6">{children}</main>
    </div>
  );
}
