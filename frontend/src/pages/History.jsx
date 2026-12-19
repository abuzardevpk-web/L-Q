import { useEffect, useState } from "react";
import { api } from "../api";

export default function History() {
  const [sessions, setSessions] = useState([]);
  const [active, setActive] = useState(null);
  const [history, setHistory] = useState([]);
  const [showJson, setShowJson] = useState({});

  useEffect(() => {
    api("/api/sessions").then((list) => {
      setSessions(list);
      if (list.length > 0) {
        open(list[0].id);
      }
    });
  }, []);

  async function open(id) {
    setActive(id);
    setHistory(await api(`/api/tutor/history/${id}`));
  }

  function toggleJson(id) {
    setShowJson((prev) => ({ ...prev, [id]: !prev[id] }));
  }

  return (
    <div className="grid gap-6 md:grid-cols-[260px_1fr]">
      <aside className="card p-4 shadow-lg space-y-3">
        <h2 className="font-display text-xl text-gold">Sessions</h2>
        <p className="text-xs text-paper/60">Select a tutoring session to view past AI responses and explanations.</p>
        <div className="space-y-1.5 pt-1">
          {sessions.length === 0 && <p className="text-xs text-paper/50 italic">No sessions found.</p>}
          {sessions.map((s) => (
            <button
              key={s.id}
              className={`w-full rounded-lg px-3 py-2.5 text-left transition-colors ${
                active === s.id ? "bg-gold/20 text-gold font-medium" : "hover:bg-white/5 text-paper/80"
              }`}
              onClick={() => open(s.id)}
            >
              <div className="font-medium text-sm truncate">{s.title}</div>
              <div className="text-[11px] text-paper/50 flex items-center justify-between mt-0.5">
                <span>{s.language}</span>
                <span>{new Date(s.updated_at || s.created_at).toLocaleDateString()}</span>
              </div>
            </button>
          ))}
        </div>
      </aside>

      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h1 className="font-display text-2xl text-gold">Tutor Interaction History</h1>
          <span className="text-xs text-paper/60">{history.length} request(s) recorded</span>
        </div>

        {history.length === 0 ? (
          <div className="card p-8 text-center text-paper/50 text-sm italic">
            Select a session from the left to view tutor history, or ask the tutor in the Workspace to generate logs.
          </div>
        ) : (
          history.map((h) => {
            const resp = h.response || {};
            return (
              <article key={h.id} className="card p-5 shadow-lg border border-white/5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-2.5">
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded px-2.5 py-0.5 text-xs font-bold uppercase tracking-wider ${
                        h.type === "debug"
                          ? "bg-clay/20 text-clay"
                          : h.type === "explain"
                          ? "bg-gold/20 text-gold"
                          : h.type === "error"
                          ? "bg-sage/20 text-sage"
                          : "bg-moss/30 text-paper"
                      }`}
                    >
                      {h.type}
                    </span>
                    <span className="text-xs text-paper/60">
                      Level: <strong className="text-paper">{h.learner_level}</strong>
                    </span>
                    {h.hint_level && (
                      <span className="text-xs text-gold">
                        Hint {h.hint_level}/3
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-paper/50 flex items-center gap-3">
                    <span>{h.latency_ms} ms</span>
                    <span>Model: {h.model_name || "Ollama"}</span>
                    <span>{new Date(h.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
                  </div>
                </div>

                {/* Structured view depending on request type */}
                {h.type === "explain" && (
                  <div className="space-y-2 text-xs">
                    {resp.summary && <p className="text-paper/90 leading-relaxed">{resp.summary}</p>}
                    {resp.line_explanations?.length > 0 && (
                      <div className="rounded-lg bg-black/30 p-2.5 max-h-40 overflow-auto space-y-1">
                        {resp.line_explanations.map((le) => (
                          <div key={le.line} className="text-paper/80">
                            <span className="font-mono text-gold font-bold mr-1.5">L{le.line}:</span>
                            {le.explanation}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {h.type === "error" && (
                  <div className="space-y-1.5 text-xs">
                    <div>
                      <span className="font-semibold text-gold">Meaning:</span>{" "}
                      <span className="text-paper/90">{resp.meaning}</span>
                    </div>
                    <div>
                      <span className="font-semibold text-clay">Likely Cause:</span>{" "}
                      <span className="text-paper/90">{resp.likely_cause}</span>
                    </div>
                    <div>
                      <span className="font-semibold text-sage">How to Avoid:</span>{" "}
                      <span className="text-paper/90">{resp.how_to_avoid}</span>
                    </div>
                  </div>
                )}

                {h.type === "debug" && (
                  <div className="space-y-2 text-xs">
                    <p className="text-paper/90 font-medium leading-relaxed">{resp.hint}</p>
                    {resp.problem_area && (
                      <p className="text-[11px] text-paper/70 bg-black/30 p-2 rounded">
                        <strong className="text-gold">Problem Area:</strong> {resp.problem_area}
                      </p>
                    )}
                    {resp.corrected_code && (
                      <pre className="overflow-auto rounded-lg bg-black/50 p-2.5 font-mono text-[11px] text-paper">
                        {resp.corrected_code}
                      </pre>
                    )}
                  </div>
                )}

                {h.type === "chat" && (
                  <div className="text-xs space-y-1.5">
                    <p className="text-paper/90 leading-relaxed">{resp.answer}</p>
                    {resp.example && (
                      <pre className="overflow-auto rounded-lg bg-black/50 p-2 font-mono text-[11px] text-paper">
                        {resp.example}
                      </pre>
                    )}
                  </div>
                )}

                {resp.concepts?.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 pt-1">
                    <span className="text-[10px] text-paper/50">Concepts:</span>
                    {resp.concepts.map((c) => (
                      <span key={c} className="rounded bg-black/30 px-2 py-0.5 text-[10px] text-sage font-mono">
                        #{c}
                      </span>
                    ))}
                  </div>
                )}

                <div className="pt-1">
                  <button
                    className="text-[11px] text-paper/50 hover:text-paper underline"
                    onClick={() => toggleJson(h.id)}
                  >
                    {showJson[h.id] ? "Hide Raw JSON" : "View Raw JSON"}
                  </button>
                  {showJson[h.id] && (
                    <pre className="mt-2 max-h-60 overflow-auto rounded bg-black/60 p-2.5 font-mono text-[10px] text-paper/75">
                      {JSON.stringify(resp, null, 2)}
                    </pre>
                  )}
                </div>
              </article>
            );
          })
        )}
      </section>
    </div>
  );
}
