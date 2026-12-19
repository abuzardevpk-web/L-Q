import Editor from "@monaco-editor/react";
import { useEffect, useMemo, useRef, useState } from "react";
import { getSelectedAgentId, setSelectedAgentId } from "../aiConfig";
import { api } from "../api";
import { useAuth } from "../auth";
import { ALL_SAMPLE_SNIPPETS, LANGUAGES, getLanguageMeta } from "../ide/languages";
import { extractErrorLine, runCodeInBrowser, stopExecution, warmupPython } from "../ide/runner";

export default function Workspace() {
  const { user } = useAuth();
  const editorRef = useRef(null);
  const monacoRef = useRef(null);
  const decorationsRef = useRef([]);

  const [sessions, setSessions] = useState([]);
  const [session, setSession] = useState(null);
  const [code, setCode] = useState(LANGUAGES[0].sample);
  const [language, setLanguage] = useState("python");
  const [customLangMode, setCustomLangMode] = useState(false);
  const [level, setLevel] = useState(user.learner_level || "beginner");
  const [action, setAction] = useState("explain");
  const [errorMessage, setErrorMessage] = useState("");
  const [hintLevel, setHintLevel] = useState(1);
  const [chatInput, setChatInput] = useState("");
  const [chat, setChat] = useState([]);
  const [analysis, setAnalysis] = useState(null);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [checking, setChecking] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [error, setError] = useState("");
  const [title, setTitle] = useState("First session");
  const [activeLine, setActiveLine] = useState(null);
  const [feedbackSent, setFeedbackSent] = useState(false);
  const [feedbackComment, setFeedbackComment] = useState("");
  const [showCommentBox, setShowCommentBox] = useState(false);

  // Agents state
  const [agents, setAgents] = useState([]);
  const [selectedAgent, setSelectedAgent] = useState(getSelectedAgentId);

  // IDE state
  const [running, setRunning] = useState(false);
  const [runtimeStatus, setRuntimeStatus] = useState("idle");
  const [stdout, setStdout] = useState("");
  const [stderr, setStderr] = useState("");
  const [plotImages, setPlotImages] = useState([]);
  const [htmlPreview, setHtmlPreview] = useState("");
  const [stdin, setStdin] = useState("");
  const [runMeta, setRunMeta] = useState(null);
  const [consoleTab, setConsoleTab] = useState("output");
  const [consoleOpen, setConsoleOpen] = useState(true);
  const [fontSize, setFontSize] = useState(14);
  const [wordWrap, setWordWrap] = useState("off");
  const [snapshotSaved, setSnapshotSaved] = useState(false);

  const langMeta = useMemo(() => getLanguageMeta(language), [language]);
  const monacoLang = langMeta.monaco;

  const loadSessions = async () => {
    const list = await api("/api/sessions");
    setSessions(list);
    return list;
  };

  const loadAgents = async () => {
    try {
      const list = await api("/api/agents");
      setAgents(list);
      const cur = getSelectedAgentId();
      if (cur && list.some((a) => a.id === cur)) {
        setSelectedAgent(cur);
      } else {
        const def = list.find((a) => a.is_default) || list[0] || null;
        setSelectedAgent(def ? def.id : null);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    (async () => {
      await loadAgents();
      const list = await loadSessions();
      if (list.length) {
        await openSession(list[0].id);
      } else {
        const created = await api("/api/sessions", {
          method: "POST",
          body: JSON.stringify({ title: "First session", language: "python", source_code: LANGUAGES[0].sample }),
        });
        await loadSessions();
        await openSession(created.id);
      }
    })();

    const onAgentsUpdated = (e) => {
      setSelectedAgent(e.detail?.selectedAgentId || getSelectedAgentId());
      loadAgents();
    };
    window.addEventListener("lqai:agents-updated", onAgentsUpdated);
    return () => window.removeEventListener("lqai:agents-updated", onAgentsUpdated);
  }, []);

  // Pre-warm Python WebAssembly runtime when Python is active
  useEffect(() => {
    if (language === "python") {
      warmupPython((st) => setRuntimeStatus(st));
    } else {
      setRuntimeStatus("ready");
    }
  }, [language]);

  // Check for "open in IDE" exercise payload
  useEffect(() => {
    const pending = localStorage.getItem("lqai_open_code");
    if (pending && session) {
      try {
        const parsed = JSON.parse(pending);
        if (parsed.code) setCode(parsed.code);
        if (parsed.language) setLanguage(parsed.language);
      } catch {
        // ignore
      }
      localStorage.removeItem("lqai_open_code");
    }
  }, [session]);

  useEffect(() => {
    if (!busy) {
      setElapsedSec(0);
      return;
    }
    const started = Date.now();
    const timer = setInterval(() => {
      setElapsedSec(Math.floor((Date.now() - started) / 1000));
    }, 500);
    return () => clearInterval(timer);
  }, [busy]);

  // Sync static analysis + runtime error markers inside Monaco Editor
  useEffect(() => {
    if (!editorRef.current || !monacoRef.current) return;
    const model = editorRef.current.getModel();
    if (!model) return;

    const markers = [];
    if (analysis?.findings) {
      for (const f of analysis.findings) {
        if (!f.line) continue;
        const sev =
          f.severity === "error"
            ? monacoRef.current.MarkerSeverity.Error
            : f.severity === "warning"
              ? monacoRef.current.MarkerSeverity.Warning
              : monacoRef.current.MarkerSeverity.Info;
        markers.push({
          startLineNumber: f.line,
          startColumn: 1,
          endLineNumber: f.line,
          endColumn: model.getLineMaxColumn(Math.min(f.line, model.getLineCount())),
          message: `[${f.tool}] ${f.message}`,
          severity: sev,
        });
      }
    }
    const rtLine = extractErrorLine(stderr, language);
    if (rtLine && rtLine <= model.getLineCount()) {
      markers.push({
        startLineNumber: rtLine,
        startColumn: 1,
        endLineNumber: rtLine,
        endColumn: model.getLineMaxColumn(rtLine),
        message: stderr.trim().split("\n").slice(-1)[0] || "Runtime error",
        severity: monacoRef.current.MarkerSeverity.Error,
      });
    }
    monacoRef.current.editor.setModelMarkers(model, "lqai", markers);
  }, [analysis, stderr, language]);

  const runRef = useRef(null);

  function handleEditorMount(editor, monaco) {
    editorRef.current = editor;
    monacoRef.current = monaco;
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => {
      runRef.current?.();
    });
  }

  function highlightLine(lineNum) {
    if (!editorRef.current || !lineNum) return;
    setActiveLine(lineNum);
    editorRef.current.revealLineInCenter(lineNum);
    editorRef.current.setPosition({ lineNumber: lineNum, column: 1 });
    editorRef.current.focus();

    decorationsRef.current = editorRef.current.deltaDecorations(decorationsRef.current, [
      {
        range: {
          startLineNumber: lineNum,
          startColumn: 1,
          endLineNumber: lineNum,
          endColumn: 1,
        },
        options: {
          isWholeLine: true,
          className: "bg-gold/25 border-l-4 border-gold",
        },
      },
    ]);
  }

  async function openSession(id) {
    const detail = await api(`/api/sessions/${id}`);
    setSession(detail);
    setLanguage(detail.language);
    setCustomLangMode(!LANGUAGES.some((l) => l.id === detail.language));
    setTitle(detail.title);
    setCode(detail.latest_code || getLanguageMeta(detail.language).sample || "");
    setChat(detail.chat_messages || []);
    setResult(detail.recent_requests?.[0] || null);
    setFeedbackSent(false);
    setStdout("");
    setStderr("");
    setPlotImages([]);
    setHtmlPreview("");
    setRunMeta(null);
  }

  async function saveCode() {
    if (!session) return;
    await api(`/api/sessions/${session.id}/snapshot`, {
      method: "POST",
      body: JSON.stringify({ source_code: code }),
    });
    setSnapshotSaved(true);
    setTimeout(() => setSnapshotSaved(false), 1800);
  }

  async function createSession() {
    const created = await api("/api/sessions", {
      method: "POST",
      body: JSON.stringify({ title: "New session", language, source_code: getLanguageMeta(language).sample }),
    });
    await loadSessions();
    await openSession(created.id);
  }

  async function onUpload(e) {
    const file = e.target.files?.[0];
    if (!file || !session) return;
    const form = new FormData();
    form.append("file", file);
    const snap = await api(`/api/sessions/${session.id}/upload`, { method: "POST", body: form });
    setCode(snap.source_code);
    const detail = await api(`/api/sessions/${session.id}`);
    setLanguage(detail.language);
    setCustomLangMode(!LANGUAGES.some((l) => l.id === detail.language));
    e.target.value = "";
  }

  function downloadCode() {
    const ext = langMeta.ext || "txt";
    const blob = new Blob([code], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(title || "program").replace(/\s+/g, "_").toLowerCase()}.${ext}`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function handleRunCode() {
    if (running) return;
    setRunning(true);
    setConsoleOpen(true);
    setConsoleTab("output");
    setStdout("");
    setStderr("");
    setPlotImages([]);
    setHtmlPreview("");
    setRunMeta(null);

    if (session) {
      api("/api/tutor/analyze", {
        method: "POST",
        body: JSON.stringify({ session_id: session.id, source_code: code, language, learner_level: level }),
      })
        .then(setAnalysis)
        .catch(() => { });
    }

    if (langMeta.runner === "html-preview") {
      const htmlDoc =
        language === "css"
          ? `<!doctype html><html><head><style>${code}</style></head><body><h2>CSS Live Preview</h2><p>Styled element preview</p><button>Button</button></body></html>`
          : code;
      setHtmlPreview(htmlDoc);
      setRunning(false);
      setRunMeta({ ok: true, durationMs: 5 });
      return;
    }

    if (langMeta.runner === "wandbox") {
      setRuntimeStatus("running");
      try {
        const res = await api("/api/tutor/execute", {
          method: "POST",
          body: JSON.stringify({ session_id: session.id, source_code: code, language, stdin }),
        });
        if (res.stdout) setStdout(res.stdout);
        if (res.stderr) setStderr(res.stderr);
        setRunMeta({ ok: res.ok, durationMs: res.duration_ms, compiler: res.compiler });
      } catch (err) {
        setStderr(err.message);
        setRunMeta({ ok: false, durationMs: 0 });
      } finally {
        setRunning(false);
        setRuntimeStatus("ready");
      }
      return;
    }

    if (langMeta.runner === "ai-only") {
      setStderr(
        `Execution sandbox is not available for '${language}' yet. Use ⚡ Check or Ask AI Tutor to analyze, debug, and explain your ${language} code!`
      );
      setRunning(false);
      setRunMeta({ ok: false, durationMs: 0 });
      return;
    }

    const res = await runCodeInBrowser({
      language,
      code,
      stdin,
      onStdout: (chunk) => setStdout((prev) => prev + chunk),
      onStderr: (chunk) => setStderr((prev) => prev + chunk),
      onImage: (dataUrl) => setPlotImages((prev) => [...prev, dataUrl]),
      onStatus: (st) => setRuntimeStatus(st),
    });

    setRunning(false);
    setRunMeta(res);
  }

  runRef.current = handleRunCode;

  function handleStopCode() {
    stopExecution((st) => setRuntimeStatus(st));
    setRunning(false);
  }

  async function runPreCheck() {
    if (!session) return;
    setChecking(true);
    setError("");
    try {
      const data = await api("/api/tutor/analyze", {
        method: "POST",
        body: JSON.stringify({
          session_id: session.id,
          source_code: code,
          language,
          learner_level: level,
        }),
      });
      setAnalysis(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setChecking(false);
    }
  }

  async function runTutor(nextHint, overrideAction, overrideErr) {
    if (!session) return;
    const targetAction = overrideAction || action;
    const targetErr = overrideErr !== undefined ? overrideErr : errorMessage;

    setBusy(true);
    setError("");
    setFeedbackSent(false);
    setShowCommentBox(false);

    api("/api/tutor/analyze", {
      method: "POST",
      body: JSON.stringify({
        session_id: session.id,
        source_code: code,
        language,
        learner_level: level,
      }),
    })
      .then((pre) => setAnalysis(pre))
      .catch(() => { });

    try {
      const hl = nextHint || hintLevel;
      let path = "/api/tutor/explain";
      const body = {
        session_id: session.id,
        source_code: code,
        language,
        learner_level: level,
        agent_id: selectedAgent || null,
      };
      if (targetAction === "error") {
        path = "/api/tutor/error";
        body.error_message = targetErr || "Runtime error occurred";
      } else if (targetAction === "debug") {
        path = "/api/tutor/debug";
        body.hint_level = hl;
        body.error_message = targetErr;
        setHintLevel(hl);
      } else if (targetAction === "chat") {
        path = "/api/tutor/chat";
        body.message = chatInput;
      }
      const data = await api(path, { method: "POST", body: JSON.stringify(body) });
      setAnalysis(data.analysis);
      setResult(data.request);
      if (targetAction === "chat") {
        setChat((prev) => [
          ...prev,
          { id: Date.now(), role: "user", message: chatInput, created_at: new Date().toISOString() },
          {
            id: Date.now() + 1,
            role: "assistant",
            message: data.request.response.answer,
            created_at: new Date().toISOString(),
          },
        ]);
        setChatInput("");
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function sendConsoleErrorToAI(mode) {
    const cleanErr = stderr.trim();
    if (!cleanErr) return;
    setErrorMessage(cleanErr);
    setAction(mode);
    if (mode === "debug") setHintLevel(1);
    runTutor(mode === "debug" ? 1 : undefined, mode, cleanErr);
  }

  async function rate(helpful) {
    if (!result) return;
    await api(`/api/tutor/${result.id}/feedback`, {
      method: "POST",
      body: JSON.stringify({ helpful, comment: feedbackComment }),
    });
    setFeedbackSent(true);
    setShowCommentBox(false);
  }

  function applyFixedCode(fixed) {
    if (!fixed) return;
    setCode(fixed);
    if (editorRef.current) {
      editorRef.current.setValue(fixed);
    }
  }

  const response = result?.response;
  const disclaimer = result?.disclaimer;
  const lineHelp = useMemo(() => response?.line_explanations || [], [response]);

  return (
    <div className="grid gap-4 lg:grid-cols-[200px_1fr_380px]">
      {/* Sessions Sidebar */}
      <aside className="card p-3.5 flex flex-col max-h-[790px]">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-display text-base font-bold">Sessions</h2>
          <button className="btn-gold px-2.5 py-1 text-xs" onClick={createSession}>
            + New
          </button>
        </div>
        <ul className="space-y-1 text-sm overflow-auto flex-1 pr-1">
          {sessions.map((s) => (
            <li key={s.id}>
              <button
                className={`w-full rounded-lg px-2.5 py-2 text-left transition-colors ${session?.id === s.id ? "bg-gold/20 text-gold font-medium" : "hover:bg-white/5 text-paper/80"
                  }`}
                onClick={() => openSession(s.id)}
              >
                <div className="truncate text-xs">{s.title}</div>
                <div className="text-[10px] font-mono text-paper/50 uppercase">{s.language}</div>
              </button>
            </li>
          ))}
        </ul>
      </aside>

      {/* Center Complete Browser IDE */}
      <section className="flex flex-col gap-3 min-w-0">
        {/* IDE Top Toolbar */}
        <div className="card p-2.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <input
              className="input py-1.5 text-xs w-36 sm:w-44"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              onBlur={async () => {
                if (session) {
                  await api(`/api/sessions/${session.id}`, { method: "PUT", body: JSON.stringify({ title, language }) });
                  loadSessions();
                }
              }}
            />
            <select
              className="input py-1.5 text-xs w-auto max-w-[200px]"
              value={customLangMode ? "__custom__" : language}
              onChange={async (e) => {
                const val = e.target.value;
                if (val === "__custom__") {
                  setCustomLangMode(true);
                  return;
                }
                setCustomLangMode(false);
                setLanguage(val);
                if (!code.trim() || ALL_SAMPLE_SNIPPETS.has(code)) {
                  setCode(getLanguageMeta(val).sample);
                }
                if (session) await api(`/api/sessions/${session.id}`, { method: "PUT", body: JSON.stringify({ language: val }) });
              }}
            >
              {LANGUAGES.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.label}
                </option>
              ))}
              <option value="__custom__">Other / Custom Language…</option>
            </select>
            {customLangMode && (
              <input
                className="input py-1.5 text-xs w-28 font-mono"
                placeholder="e.g. elixir"
                value={language}
                onChange={(e) => setLanguage(e.target.value.toLowerCase())}
                onBlur={async () => {
                  if (session && language.trim()) {
                    await api(`/api/sessions/${session.id}`, { method: "PUT", body: JSON.stringify({ language }) });
                  }
                }}
              />
            )}
            <select className="input py-1.5 text-xs w-auto" value={level} onChange={(e) => setLevel(e.target.value)}>
              <option value="beginner">Beginner</option>
              <option value="intermediate">Intermediate</option>
              <option value="advanced">Advanced</option>
            </select>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {!running ? (
              <button
                className="btn-gold py-1.5 px-3.5 text-xs flex items-center gap-1.5"
                onClick={handleRunCode}
                title="Run code (Ctrl+Enter)"
              >
                <span>▶</span>
                <span>{langMeta.runner === "html-preview" ? "Preview" : "Run Code"}</span>
              </button>
            ) : (
              <button
                className="btn py-1.5 px-3.5 text-xs bg-clay text-white hover:brightness-110"
                onClick={handleStopCode}
              >
                ■ Stop
              </button>
            )}

            <button className="btn-ghost py-1.5 px-2.5 text-xs" onClick={saveCode} title="Save code snapshot">
              {snapshotSaved ? "✓ Saved" : "Save"}
            </button>
            <label className="btn-ghost py-1.5 px-2.5 text-xs cursor-pointer" title="Upload source code file">
              Upload
              <input
                type="file"
                accept=".py,.js,.mjs,.jsx,.ts,.tsx,.c,.h,.cpp,.cc,.hpp,.java,.php,.cs,.go,.rs,.rb,.sql,.sh,.swift,.scala,.lua,.pl,.r,.hs,.kt,.dart,.html,.htm,.css"
                className="hidden"
                onChange={onUpload}
              />
            </label>
            <button className="btn-ghost py-1.5 px-2.5 text-xs" onClick={downloadCode} title="Download code file">
              Download
            </button>
            <select
              className="input py-1 text-[11px] w-auto"
              value={fontSize}
              onChange={(e) => setFontSize(Number(e.target.value))}
              title="Editor font size"
            >
              <option value={12}>12px</option>
              <option value={14}>14px</option>
              <option value={16}>16px</option>
            </select>
            <button
              className={`btn-ghost py-1 px-2 text-[11px] ${wordWrap === "on" ? "border-gold text-gold" : ""}`}
              onClick={() => setWordWrap((w) => (w === "on" ? "off" : "on"))}
              title="Toggle word wrap"
            >
              Wrap
            </button>
          </div>
        </div>

        {/* Monaco Code Editor */}
        <div className="overflow-hidden rounded-2xl border border-white/10 shadow-xl bg-[#1e1e1e]">
          <div className="flex items-center justify-between bg-[#0b101d] px-3 py-1.5 border-b border-white/10 text-[11px] font-mono text-paper/70">
            <div className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-gold" />
              <span>
                {language === "java" ? "Main.java" : `main.${langMeta.ext}`}
              </span>
              <span className="text-paper/40 hidden sm:inline">· Ctrl+Enter to Run</span>
            </div>
            <div className="flex items-center gap-2">
              <span
                className={`text-[10px] px-2 py-0.5 rounded-full ${runtimeStatus === "loading"
                  ? "bg-gold/20 text-gold"
                  : runtimeStatus === "running"
                    ? "bg-sky-500/20 text-sky-300 animate-pulse"
                    : "bg-sage/15 text-sage"
                  }`}
              >
                {langMeta.runner === "pyodide"
                  ? runtimeStatus === "loading"
                    ? "Loading Python WASM…"
                    : runtimeStatus === "running"
                      ? "Running Python…"
                      : "Python WASM Ready"
                  : langMeta.runner === "js-worker"
                    ? runtimeStatus === "running"
                      ? "Running JS…"
                      : "JS Sandbox Ready"
                    : langMeta.runner === "html-preview"
                      ? "Live Browser Preview"
                      : langMeta.runner === "wandbox"
                        ? runtimeStatus === "running"
                          ? `Running ${language.toUpperCase()}…`
                          : `${language.toUpperCase()} Online Sandbox`
                        : `${language.toUpperCase()} AI Tutor`}
              </span>
            </div>
          </div>
          <Editor
            height={consoleOpen ? "380px" : "580px"}
            theme="vs-dark"
            language={monacoLang}
            value={code}
            onMount={handleEditorMount}
            onChange={(v) => setCode(v || "")}
            options={{
              minimap: { enabled: false },
              fontSize,
              wordWrap,
              fontFamily: "IBM Plex Mono, monospace",
              scrollBeyondLastLine: false,
              automaticLayout: true,
              tabSize: language === "python" ? 4 : 2,
            }}
          />
        </div>

        {/* Integrated Terminal / Output Console */}
        <div className="card overflow-hidden border border-white/10">
          <div className="flex items-center justify-between bg-black/40 px-3 py-1.5 border-b border-white/10">
            <div className="flex items-center gap-2">
              <button
                className={`px-2.5 py-1 rounded text-xs font-medium ${consoleTab === "output" ? "bg-white/10 text-gold" : "text-paper/60 hover:text-paper"
                  }`}
                onClick={() => {
                  setConsoleTab("output");
                  setConsoleOpen(true);
                }}
              >
                Console Output
              </button>
              <button
                className={`px-2.5 py-1 rounded text-xs font-medium ${consoleTab === "stdin" ? "bg-white/10 text-gold" : "text-paper/60 hover:text-paper"
                  }`}
                onClick={() => {
                  setConsoleTab("stdin");
                  setConsoleOpen(true);
                }}
              >
                Input (stdin)
              </button>
              {runMeta && (
                <span className={`text-[11px] font-mono ${runMeta.ok ? "text-sage" : "text-clay"}`}>
                  {runMeta.ok ? `✓ Exited 0 (${runMeta.durationMs} ms)` : `✕ Error (${runMeta.durationMs} ms)`}
                </span>
              )}
            </div>
            <div className="flex items-center gap-2">
              <button
                className="text-[11px] text-paper/60 hover:text-paper px-1.5"
                onClick={() => {
                  setStdout("");
                  setStderr("");
                  setPlotImages([]);
                  setHtmlPreview("");
                  setRunMeta(null);
                }}
              >
                Clear
              </button>
              <button
                className="text-[11px] text-paper/60 hover:text-paper px-1.5"
                onClick={() => setConsoleOpen((o) => !o)}
              >
                {consoleOpen ? "▾ Hide" : "▴ Show"}
              </button>
            </div>
          </div>

          {consoleOpen && (
            <div className="p-3 bg-[#060911] min-h-[160px] max-h-[340px] overflow-auto font-mono text-xs">
              {consoleTab === "stdin" ? (
                <div className="space-y-1.5">
                  <p className="text-[11px] font-sans text-paper/60">
                    Enter line-by-line inputs consumed by Python <code>input()</code> or JS <code>prompt()</code>:
                  </p>
                  <textarea
                    className="input min-h-[100px] text-xs font-mono"
                    placeholder={"Alice\n25"}
                    value={stdin}
                    onChange={(e) => setStdin(e.target.value)}
                  />
                </div>
              ) : (
                <div className="space-y-2">
                  {!stdout && !stderr && !plotImages.length && !htmlPreview && !running && (
                    <p className="text-paper/40 italic font-sans">
                      Click <strong>▶ Run Code</strong> (or press <strong>Ctrl+Enter</strong>) to execute your program.
                    </p>
                  )}
                  {running && !stdout && !stderr && !plotImages.length && (
                    <p className="text-sky-300 animate-pulse">Running in sandbox…</p>
                  )}
                  {htmlPreview && (
                    <iframe
                      title="Live HTML Preview"
                      sandbox="allow-scripts"
                      srcDoc={htmlPreview}
                      className="w-full h-56 rounded-xl border border-white/10 bg-white"
                    />
                  )}
                  {stdout && <pre className="whitespace-pre-wrap text-paper leading-relaxed">{stdout}</pre>}
                  {plotImages.length > 0 && (
                    <div className="space-y-2 pt-1">
                      {plotImages.map((src, idx) => (
                        <img
                          key={idx}
                          src={src}
                          alt={`Plot ${idx + 1}`}
                          className="max-w-full rounded-xl border border-white/10 bg-white p-1 shadow-lg"
                        />
                      ))}
                    </div>
                  )}
                  {stderr && (
                    <div className="space-y-2">
                      <pre className="whitespace-pre-wrap text-clay bg-clay/10 p-2.5 rounded-lg border border-clay/30 leading-relaxed">
                        {stderr}
                      </pre>
                      <div className="flex flex-wrap gap-2 font-sans">
                        <button
                          className="btn-gold py-1 px-3 text-xs"
                          disabled={busy}
                          onClick={() => sendConsoleErrorToAI("error")}
                        >
                          ✨ Explain This Error with L&Q AI
                        </button>
                        <button
                          className="btn-ghost py-1 px-3 text-xs"
                          disabled={busy}
                          onClick={() => sendConsoleErrorToAI("debug")}
                        >
                          🐞 Debug with Hints
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      {/* Right AI Tutor & Agents Panel */}
      <aside className="card flex max-h-[790px] flex-col p-4 shadow-xl">
        {/* Online Agent Selector */}
        <div className="mb-3 flex items-center gap-1.5 rounded-xl bg-black/30 p-1.5 border border-white/5">
          <select
            className="input py-1 px-2 text-xs flex-1 border-0 bg-transparent"
            value={selectedAgent || ""}
            onChange={(e) => {
              const val = e.target.value ? Number(e.target.value) : null;
              setSelectedAgent(val);
              setSelectedAgentId(val);
            }}
            title="Select Online AI Agent API"
          >
            <option value="">☁️ Server Default Online LLM</option>
            {agents.map((a) => (
              <option key={a.id} value={a.id}>
                ☁️ {a.name} ({a.model})
              </option>
            ))}
          </select>
          <button
            type="button"
            className="btn-ghost py-1 px-2.5 text-[11px] shrink-0"
            onClick={() => window.dispatchEvent(new CustomEvent("lqai:open-ai-modal", { detail: { addNew: true } }))}
            title="Add your own Online LLM / Agent API key"
          >
            + Add Agent
          </button>
        </div>

        <div className="flex flex-wrap gap-1.5 border-b border-white/10 pb-3">
          {[
            { id: "explain", label: "Explain" },
            { id: "error", label: "Error Help" },
            { id: "debug", label: "Debug (Hints)" },
            { id: "chat", label: "Code Chat" },
          ].map(({ id, label }) => (
            <button
              key={id}
              className={`rounded-lg px-2.5 py-1.5 text-xs font-medium transition-all ${action === id ? "bg-gold text-ink shadow" : "bg-white/5 hover:bg-white/10 text-paper/80"
                }`}
              onClick={() => setAction(id)}
            >
              {label}
            </button>
          ))}
        </div>

        {(action === "error" || action === "debug") && (
          <textarea
            className="input mt-3 min-h-20 text-xs font-mono"
            placeholder="Paste error message or click 'Explain This Error' from the console after running code..."
            value={errorMessage}
            onChange={(e) => setErrorMessage(e.target.value)}
          />
        )}
        {action === "debug" && (
          <div className="mt-2.5 flex items-center justify-between text-xs text-paper/70">
            <span>
              Hint Level: <strong className="text-gold">{hintLevel} of 3</strong>
            </span>
            <span className="text-[11px] text-paper/50">
              {hintLevel === 1 ? "Nudge" : hintLevel === 2 ? "Specific Bug" : "Full Fix & Diff"}
            </span>
          </div>
        )}
        {action === "chat" && (
          <textarea
            className="input mt-3 min-h-20 text-xs"
            placeholder="Ask a question about this code (e.g. How does this loop work? What if nums is empty?)..."
            value={chatInput}
            onChange={(e) => setChatInput(e.target.value)}
          />
        )}

        <div className="mt-3 flex gap-2">
          <button className="btn-gold flex-1 py-2 text-xs font-bold" disabled={busy} onClick={() => runTutor()}>
            {busy
              ? `Analyzing… ${elapsedSec > 0 ? `(${elapsedSec}s)` : ""}`
              : action === "debug"
                ? `Get Hint ${hintLevel}`
                : "Ask AI Tutor"}
          </button>
          <button
            type="button"
            className="btn-ghost px-2.5 py-2 text-xs"
            disabled={checking || busy}
            onClick={runPreCheck}
            title="Instant syntax & lint pre-check"
          >
            {checking ? "…" : "⚡ Check"}
          </button>
          {action === "debug" && hintLevel < 3 && (
            <button
              className="btn-ghost px-2.5 py-2 text-xs"
              disabled={busy}
              onClick={() => runTutor(Math.min(hintLevel + 1, 3))}
            >
              Next →
            </button>
          )}
        </div>
        {error && <p className="mt-2 text-xs text-clay bg-clay/10 p-2 rounded-lg">{error}</p>}

        <div className="mt-3 min-h-0 flex-1 overflow-auto space-y-3 text-sm pr-1">
          {analysis && (
            <div className="rounded-xl bg-black/30 p-3 border border-white/5 text-xs">
              <div className="flex items-center justify-between">
                <span className="uppercase tracking-wider text-[10px] text-sage font-semibold">Rule-Based Pre-Checks</span>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] ${analysis.syntax_ok ? "bg-sage/20 text-sage" : "bg-clay/20 text-clay"
                    }`}
                >
                  {analysis.syntax_ok ? "Syntax: Valid" : "Syntax: Error"}
                </span>
              </div>
              <ul className="mt-2 space-y-1 text-paper/85">
                {analysis.findings.slice(0, 8).map((f, i) => (
                  <li
                    key={i}
                    onClick={() => f.line && highlightLine(f.line)}
                    className={`cursor-pointer rounded px-1.5 py-1 transition-colors hover:bg-white/10 ${f.severity === "error" ? "text-clay font-medium" : f.severity === "warning" ? "text-gold" : "text-paper/80"
                      }`}
                  >
                    {f.line ? <strong className="underline mr-1">L{f.line}:</strong> : null}
                    {f.message}
                  </li>
                ))}
                {analysis.findings.length === 0 && <li className="text-paper/50 italic">No syntax or lint warnings found.</li>}
              </ul>
            </div>
          )}

          {action === "chat" &&
            chat.map((m) => (
              <div
                key={m.id}
                className={`rounded-xl p-3 text-xs leading-relaxed ${m.role === "user"
                  ? "bg-gold/10 text-paper ml-4 border-l-2 border-gold"
                  : "bg-black/30 text-paper mr-4 border-l-2 border-sage"
                  }`}
              >
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-sage">
                  {m.role === "user" ? "You" : "L&Q AI"}
                </div>
                <div className="whitespace-pre-wrap font-sans">{m.message}</div>
              </div>
            ))}

          {response && action !== "chat" && (
            <div className="space-y-3">
              {response.summary && (
                <div className="rounded-xl bg-black/20 p-3">
                  <h4 className="text-xs uppercase tracking-wide text-gold font-semibold mb-1">Code Summary</h4>
                  <p className="text-xs text-paper/90 leading-relaxed">{response.summary}</p>
                </div>
              )}

              {response.meaning && (
                <div className="space-y-2 rounded-xl bg-black/20 p-3 text-xs">
                  <div>
                    <span className="font-semibold text-gold">Meaning:</span>{" "}
                    <span className="text-paper/90">{response.meaning}</span>
                  </div>
                  <div>
                    <span className="font-semibold text-clay">Likely Cause:</span>{" "}
                    <span className="text-paper/90">{response.likely_cause}</span>
                  </div>
                  <div>
                    <span className="font-semibold text-sage">How to Avoid:</span>{" "}
                    <span className="text-paper/90">{response.how_to_avoid}</span>
                  </div>
                </div>
              )}

              {response.hint && (
                <div className="space-y-2 rounded-xl bg-black/20 p-3 text-xs">
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-gold/20 px-2 py-0.5 font-bold text-gold">
                      Hint {response.hint_level || hintLevel}
                    </span>
                    <span className="text-paper/60">
                      {response.hint_level === 1 ? "Gentle Nudge" : response.hint_level === 2 ? "Specific Bug" : "Solution"}
                    </span>
                  </div>
                  <p className="text-paper/90 leading-relaxed">{response.hint}</p>
                  {response.problem_area && (
                    <div className="text-[11px] text-paper/70 bg-black/40 p-2 rounded">
                      <strong className="text-sage">Problem Area:</strong> {response.problem_area}
                    </div>
                  )}
                  {response.corrected_code && (
                    <div className="mt-2 space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] font-semibold text-sage">Corrected Solution:</span>
                        <button
                          className="btn-gold py-0.5 px-2 text-[10px]"
                          onClick={() => applyFixedCode(response.corrected_code)}
                        >
                          Apply Fix to Editor
                        </button>
                      </div>
                      <pre className="overflow-auto rounded-lg bg-black/50 p-2.5 font-mono text-[11px] text-paper">
                        {response.corrected_code}
                      </pre>
                    </div>
                  )}
                  {response.before_after && (
                    <div className="mt-1 text-[11px] text-paper/70 italic bg-moss/20 p-2 rounded">
                      {response.before_after}
                    </div>
                  )}
                </div>
              )}

              {lineHelp.length > 0 && (
                <div className="rounded-xl bg-black/20 p-3">
                  <h4 className="text-xs uppercase tracking-wide text-gold font-semibold mb-2">Line-by-Line Explanation</h4>
                  <ol className="space-y-1 text-xs">
                    {lineHelp.map((item) => (
                      <li
                        key={item.line}
                        onClick={() => highlightLine(item.line)}
                        className={`cursor-pointer rounded p-1.5 transition-colors hover:bg-white/10 ${activeLine === item.line ? "bg-gold/20 text-gold" : "text-paper/90"
                          }`}
                      >
                        <span className="font-mono font-bold text-gold mr-1.5">L{item.line}.</span>
                        <span>{item.explanation}</span>
                      </li>
                    ))}
                  </ol>
                </div>
              )}

              {response.concepts?.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  <span className="text-[11px] text-paper/50">Concepts detected:</span>
                  {response.concepts.map((c) => (
                    <span key={c} className="rounded-full bg-sage/20 px-2 py-0.5 text-[10px] text-sage font-medium">
                      #{c}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {result && (
          <div className="mt-1 flex items-center justify-between text-[10px] text-paper/45">
            <span>Model: {result.model_name || "heuristic"}</span>
            <span>{result.latency_ms} ms</span>
          </div>
        )}
        {disclaimer && <p className="mt-1 text-[10px] text-paper/40 italic text-center">{disclaimer}</p>}

        {result && (
          <div className="mt-2 border-t border-white/10 pt-2 text-xs">
            {feedbackSent ? (
              <p className="text-center text-xs text-sage font-medium">✓ Feedback submitted. Thank you!</p>
            ) : (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] text-paper/60">Was this response helpful?</span>
                  <div className="flex gap-1.5">
                    <button className="btn-ghost py-1 px-2.5 text-xs hover:text-sage" onClick={() => rate(true)}>
                      👍 Yes
                    </button>
                    <button className="btn-ghost py-1 px-2.5 text-xs hover:text-clay" onClick={() => rate(false)}>
                      👎 No
                    </button>
                    <button
                      className="text-[11px] text-paper/50 underline px-1"
                      onClick={() => setShowCommentBox(!showCommentBox)}
                    >
                      Comment
                    </button>
                  </div>
                </div>
                {showCommentBox && (
                  <div className="flex gap-1.5">
                    <input
                      className="input py-1 text-xs flex-1"
                      placeholder="Optional feedback comment..."
                      value={feedbackComment}
                      onChange={(e) => setFeedbackComment(e.target.value)}
                    />
                    <button className="btn-gold py-1 px-2.5 text-xs" onClick={() => rate(true)}>
                      Send
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </aside>
    </div>
  );
}
