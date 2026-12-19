import { Link } from "react-router-dom";

const steps = [
  "Register or log in, then add any Online AI Agent API (Groq, Gemini, OpenRouter, Ollama Cloud, OpenAI)",
  "Write and run Python or JavaScript live inside the built-in browser IDE",
  "Click to explain code, decode runtime tracebacks, debug with 3-tier hints, or chat",
  "Track concept mastery on your dashboard and practice weak topics in the IDE",
];

export default function Landing() {
  return (
    <div className="min-h-screen text-paper">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <div className="flex items-center gap-2">
          <span className="font-display text-3xl font-extrabold tracking-tight text-transparent bg-clip-text bg-gradient-to-r from-sky-400 via-indigo-400 to-purple-400">
            L&Q AI
          </span>
          <span className="text-xs uppercase tracking-widest text-sky-400/80 font-mono border-l border-white/20 pl-2.5">
            Learn & Question
          </span>
        </div>
        <div className="flex gap-3">
          <Link to="/login" className="btn-ghost">
            Log in
          </Link>
          <Link to="/register" className="btn-gold">
            Start learning
          </Link>
        </div>
      </header>
      <section className="mx-auto grid max-w-6xl gap-12 px-6 py-16 lg:grid-cols-2 items-center">
        <div>
          <div className="inline-flex items-center gap-2 rounded-full border border-sky-500/30 bg-sky-500/10 px-3.5 py-1 text-xs font-medium text-sky-300">
            <span className="h-2 w-2 rounded-full bg-cyan-400 animate-ping" />
            AI-Integrated Web Platform
          </div>
          <h1 className="mt-5 font-display text-5xl sm:text-6xl font-extrabold leading-[1.15] text-paper">
            Learn and Question your code — without copying flat answers.
          </h1>
          <p className="mt-6 max-w-xl text-lg text-slate-300 leading-relaxed">
            <strong>L&Q AI (Learn & Question)</strong> explains programs line-by-line, decodes cryptic errors into plain language, guides debugging with graduated 3-tier hints, and tracks your recurring mistakes by concept.
          </p>
          <div className="mt-8 flex flex-wrap gap-4">
            <Link to="/register" className="btn-gold px-7 py-3 text-base">
              Create student account
            </Link>
            <Link to="/login" className="btn-ghost px-6 py-3 text-base">
              Explore demo login
            </Link>
          </div>
        </div>
        <ol className="card space-y-5 p-8 border border-white/10 shadow-2xl">
          <h2 className="text-xs uppercase tracking-wider text-sky-400 font-bold font-mono">
            How L&Q AI Works
          </h2>
          {steps.map((step, i) => (
            <li key={step} className="flex gap-4 items-start">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 font-bold text-slate-950 text-sm shadow">
                {i + 1}
              </span>
              <span className="pt-1 text-slate-200 text-sm leading-relaxed">{step}</span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
