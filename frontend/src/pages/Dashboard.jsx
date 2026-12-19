import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { getSelectedAgentId } from "../aiConfig";
import { api } from "../api";

export default function Dashboard() {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [exercises, setExercises] = useState([]);
  const [solution, setSolution] = useState({});
  const [generating, setGenerating] = useState(false);
  const [copiedId, setCopiedId] = useState(null);

  async function load() {
    setData(await api("/api/learning/dashboard"));
    setExercises(await api("/api/learning/exercises"));
  }

  useEffect(() => {
    load();
  }, []);

  async function generate(conceptName) {
    setGenerating(true);
    try {
      const params = new URLSearchParams();
      if (conceptName) {
        params.set("concept", conceptName);
        params.set("language", "python");
      }
      const agentId = getSelectedAgentId();
      if (agentId) params.set("agent_id", String(agentId));
      await api(`/api/learning/exercises/generate?${params.toString()}`, { method: "POST" });
      await load();
    } finally {
      setGenerating(false);
    }
  }

  function openInIde(codeText) {
    localStorage.setItem("lqai_open_code", JSON.stringify({ code: codeText, language: "python" }));
    navigate("/app");
  }

  async function reveal(id) {
    const res = await api(`/api/learning/exercises/${id}/solution`);
    setSolution((s) => ({ ...s, [id]: res.solution }));
  }

  async function complete(id) {
    await api(`/api/learning/exercises/${id}/complete`, { method: "POST" });
    load();
  }

  function copyCode(id, text) {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  }

  if (!data) return <div className="p-8 text-paper/70">Loading progress dashboard…</div>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl text-gold">Learning Analytics & Progress</h1>
          <p className="text-xs text-paper/60 mt-1">Track your recurring mistakes by programming concept and practice weak areas.</p>
        </div>
        <button className="btn-gold" disabled={generating} onClick={() => generate()}>
          {generating ? "Generating…" : "Generate Practice Task"}
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-4">
        {[
          ["Sessions", data.sessions_count],
          ["Tutor requests", data.requests_count],
          ["Open mistakes", data.unresolved_mistakes],
          ["Resolved", data.resolved_mistakes],
        ].map(([label, value]) => (
          <div key={label} className="card p-4 shadow-md">
            <p className="text-xs uppercase tracking-wide text-sage font-medium">{label}</p>
            <p className="font-display text-3xl mt-1">{value}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-5 shadow-lg">
          <h2 className="mb-1 font-display text-xl text-paper">Mistakes Over Time</h2>
          <p className="text-xs text-paper/60 mb-4">Daily frequency of issues flagged across all tutoring sessions.</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ffffff15" />
                <XAxis dataKey="date" tick={{ fill: "#f4efe488", fontSize: 10 }} />
                <YAxis tick={{ fill: "#f4efe488", fontSize: 10 }} allowDecimals={false} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#142c22", borderColor: "#ffffff22", borderRadius: "8px", fontSize: "12px" }}
                />
                <Bar dataKey="mistakes" fill="#c9a227" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5 shadow-lg">
          <h2 className="mb-1 font-display text-xl text-paper">Concept Mastery</h2>
          <p className="text-xs text-paper/60 mb-4">Mastery status derived from unresolved vs resolved mistakes.</p>
          <ul className="space-y-2.5 max-h-64 overflow-auto pr-1">
            {data.by_concept.length === 0 && (
              <li className="text-paper/50 text-sm italic py-4 text-center">No mistakes recorded yet. Start working in the Workspace to analyze code!</li>
            )}
            {data.by_concept.map((c) => (
              <li key={c.concept} className="flex items-center justify-between rounded-xl bg-black/25 px-3.5 py-2.5 border border-white/5">
                <div>
                  <span className="font-mono text-sm font-medium text-paper">{c.concept}</span>
                  <div className="text-[11px] text-paper/50">
                    {c.unresolved} unresolved / {c.total} total
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${c.mastery === "mastered"
                      ? "bg-sage/20 text-sage"
                      : c.mastery === "improving"
                        ? "bg-gold/20 text-gold"
                        : "bg-clay/20 text-clay"
                      }`}
                  >
                    {c.mastery}
                  </span>
                  <button
                    className="btn-ghost py-1 px-2 text-xs"
                    disabled={generating}
                    onClick={() => generate(c.concept)}
                    title={`Generate exercise for ${c.concept}`}
                  >
                    Practice
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>

      <div className="card p-5 shadow-lg">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="font-display text-xl text-paper">Practice Exercises for Weak Topics</h2>
            <p className="text-xs text-paper/60 mt-0.5">Exercises generated specifically to reinforce weak programming concepts.</p>
          </div>
          <button className="btn-gold text-xs" disabled={generating} onClick={() => generate()}>
            {generating ? "Generating…" : "+ New Exercise"}
          </button>
        </div>

        {exercises.length === 0 ? (
          <p className="text-paper/50 text-sm italic py-4">No exercises generated yet. Click "Generate Practice Task" to start!</p>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {exercises.map((ex) => (
              <article key={ex.id} className="rounded-xl border border-white/10 bg-black/20 p-4 space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-semibold text-paper text-sm">{ex.title}</h3>
                  <span
                    className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase ${ex.status === "done" ? "bg-sage/20 text-sage" : "bg-gold/20 text-gold"
                      }`}
                  >
                    {ex.status === "done" ? "Completed" : "Open"}
                  </span>
                </div>
                <p className="text-xs text-paper/80 leading-relaxed">{ex.description}</p>
                <div className="flex items-center gap-1.5 text-xs">
                  <span className="text-[11px] text-paper/50">Concept:</span>
                  <span className="rounded bg-gold/15 px-2 py-0.5 text-[10px] font-medium text-gold font-mono">
                    #{ex.concept_name}
                  </span>
                </div>

                {ex.starter_code && (
                  <div className="relative">
                    <pre className="overflow-auto rounded-lg bg-black/50 p-2.5 font-mono text-[11px] text-paper leading-snug">
                      {ex.starter_code}
                    </pre>
                    <button
                      className="absolute top-1.5 right-1.5 btn-ghost py-0.5 px-2 text-[10px]"
                      onClick={() => copyCode(ex.id, ex.starter_code)}
                    >
                      {copiedId === ex.id ? "Copied!" : "Copy code"}
                    </button>
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button className="btn-ghost py-1 px-3 text-xs" onClick={() => openInIde(ex.starter_code)}>
                    ▶ Open in IDE
                  </button>
                  <button className="btn-ghost py-1 px-3 text-xs" onClick={() => reveal(ex.id)}>
                    {solution[ex.id] || ex.solution ? "Hide Solution" : "Reveal Solution"}
                  </button>
                  {ex.status !== "done" && (
                    <button className="btn-gold py-1 px-3 text-xs" onClick={() => complete(ex.id)}>
                      Mark Complete ✓
                    </button>
                  )}
                </div>

                {(solution[ex.id] || ex.solution) && (
                  <div className="mt-2 rounded-lg bg-moss/30 p-2.5 border border-sage/30">
                    <p className="text-[10px] font-bold text-sage uppercase tracking-wider mb-1">Model Solution:</p>
                    <pre className="overflow-auto font-mono text-[11px] text-paper/90 whitespace-pre-wrap">
                      {solution[ex.id] || ex.solution}
                    </pre>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
