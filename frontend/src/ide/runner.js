// Client-side sandboxed code runner (100% in-browser; zero code ever runs on the server).

const PYODIDE_CDN = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/";

let pyWorker = null;
let pyReady = false;
let pyPending = null;
let activeJsWorker = null;
let activeJsTimer = null;

const JS_WORKER_SOURCE = `
self.onmessage = function(e) {
  const { code, stdin } = e.data;
  const inputLines = (stdin || "").split(/\\r?\\n/);
  let inputIdx = 0;

  const formatArg = (v) => {
    if (v === undefined) return "undefined";
    if (v === null) return "null";
    if (typeof v === "string") return v;
    if (v instanceof Error) return v.stack || (v.name + ": " + v.message);
    try { return JSON.stringify(v, null, 2); } catch { return String(v); }
  };

  const stdout = [];
  const stderr = [];
  const send = (type, text) => self.postMessage({ type, text });

  const console = {
    log: (...args) => { const line = args.map(formatArg).join(" "); stdout.push(line); send("stdout", line + "\\n"); },
    info: (...args) => { const line = args.map(formatArg).join(" "); stdout.push(line); send("stdout", line + "\\n"); },
    warn: (...args) => { const line = "[warn] " + args.map(formatArg).join(" "); stdout.push(line); send("stdout", line + "\\n"); },
    error: (...args) => { const line = args.map(formatArg).join(" "); stderr.push(line); send("stderr", line + "\\n"); },
  };

  const prompt = (msg) => {
    if (msg) {
      stdout.push(String(msg));
      send("stdout", String(msg) + "\\n");
    }
    if (inputIdx < inputLines.length) {
      return inputLines[inputIdx++];
    }
    return "";
  };

  const started = performance.now();
  try {
    const fn = new Function("console", "prompt", "\\"use strict\\";\\n" + code);
    const ret = fn(console, prompt);
    if (ret instanceof Promise) {
      ret.then(() => {
        self.postMessage({ type: "done", ok: true, durationMs: Math.round(performance.now() - started) });
      }).catch((err) => {
        const msg = err && err.stack ? err.stack : String(err);
        send("stderr", msg + "\\n");
        self.postMessage({ type: "done", ok: false, error: msg, durationMs: Math.round(performance.now() - started) });
      });
    } else {
      self.postMessage({ type: "done", ok: true, durationMs: Math.round(performance.now() - started) });
    }
  } catch (err) {
    const msg = err && err.stack ? err.stack : (err && err.message ? err.name + ": " + err.message : String(err));
    send("stderr", msg + "\\n");
    self.postMessage({ type: "done", ok: false, error: msg, durationMs: Math.round(performance.now() - started) });
  }
};
`;

const PY_WORKER_SOURCE = `
importScripts("${PYODIDE_CDN}pyodide.js");

let pyodidePromise = null;

async function getPyodide() {
  if (!pyodidePromise) {
    self.postMessage({ type: "status", status: "loading" });
    pyodidePromise = loadPyodide({ indexURL: "${PYODIDE_CDN}" }).then((py) => {
      self.postMessage({ type: "status", status: "ready" });
      return py;
    });
  }
  return pyodidePromise;
}

self.onmessage = async function(e) {
  const { id, action, code, stdin } = e.data;
  if (action === "warmup") {
    try {
      await getPyodide();
    } catch (err) {
      self.postMessage({ type: "status", status: "error", text: String(err) });
    }
    return;
  }

  const started = performance.now();
  try {
    const pyodide = await getPyodide();
    self.postMessage({ type: "status", status: "running" });

    pyodide.setStdout({ batched: (txt) => self.postMessage({ type: "stdout", id, text: txt + "\\n" }) });
    pyodide.setStderr({ batched: (txt) => self.postMessage({ type: "stderr", id, text: txt + "\\n" }) });

    const lines = (stdin || "").split(/\\r?\\n/);
    let idx = 0;
    pyodide.globals.set("__lq_stdin_lines__", lines);
    pyodide.globals.set("__lq_read_input__", (promptText = "") => {
      if (promptText) {
        self.postMessage({ type: "stdout", id, text: String(promptText) });
      }
      if (idx < lines.length) {
        const val = lines[idx++];
        self.postMessage({ type: "stdout", id, text: val + "\\n" });
        return val;
      }
      return "";
    });

    await pyodide.runPythonAsync(\`
import builtins, os
os.environ["MPLBACKEND"] = "Agg"
def _lq_input(prompt=""):
    return __lq_read_input__(prompt)
builtins.input = _lq_input
\`);

    try {
      await pyodide.loadPackagesFromImports(code);
    } catch (_) {
      // Ignore optional package lookup errors; Python itself will raise ImportError if invalid
    }

    pyodide.globals.set("__lq_emit_image__", (dataUrl) => {
      self.postMessage({ type: "image", id, dataUrl });
    });

    await pyodide.runPythonAsync(\`
import importlib.util
if importlib.util.find_spec("matplotlib") is not None:
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt
    import io, base64

    def _lq_flush_figs(*args, **kwargs):
        for num in list(plt.get_fignums()):
            fig = plt.figure(num)
            buf = io.BytesIO()
            fig.savefig(buf, format="png", bbox_inches="tight", dpi=130, facecolor="white")
            buf.seek(0)
            b64 = base64.b64encode(buf.read()).decode("ascii")
            __lq_emit_image__("data:image/png;base64," + b64)
            plt.close(fig)

    plt.show = _lq_flush_figs
\`);

    await pyodide.runPythonAsync(code);

    await pyodide.runPythonAsync(\`
import sys
if "matplotlib.pyplot" in sys.modules:
    import matplotlib.pyplot as plt
    if plt.get_fignums():
        _lq_flush_figs()
\`);

    self.postMessage({ type: "done", id, ok: true, durationMs: Math.round(performance.now() - started) });
  } catch (err) {
    const msg = err && err.message ? err.message : String(err);
    self.postMessage({ type: "stderr", id, text: msg + "\\n" });
    self.postMessage({ type: "done", id, ok: false, error: msg, durationMs: Math.round(performance.now() - started) });
  } finally {
    self.postMessage({ type: "status", status: "ready" });
  }
};
`;

function ensurePyWorker(onStatus) {
  if (!pyWorker) {
    const blob = new Blob([PY_WORKER_SOURCE], { type: "application/javascript" });
    const url = URL.createObjectURL(blob);
    pyWorker = new Worker(url);
    URL.revokeObjectURL(url);
    pyReady = false;
    pyWorker.onmessage = (e) => {
      const msg = e.data;
      if (msg.type === "status") {
        if (msg.status === "ready") pyReady = true;
        onStatus?.(msg.status);
        return;
      }
      if (!pyPending || msg.id !== pyPending.id) return;
      if (msg.type === "stdout") pyPending.onStdout?.(msg.text);
      if (msg.type === "stderr") pyPending.onStderr?.(msg.text);
      if (msg.type === "image") pyPending.onImage?.(msg.dataUrl);
      if (msg.type === "done") {
        const resolve = pyPending.resolve;
        clearTimeout(pyPending.timer);
        pyPending = null;
        resolve({ ok: msg.ok, durationMs: msg.durationMs, error: msg.error || "" });
      }
    };
    pyWorker.onerror = (err) => {
      onStatus?.("error");
      if (pyPending) {
        const resolve = pyPending.resolve;
        clearTimeout(pyPending.timer);
        pyPending = null;
        resolve({ ok: false, durationMs: 0, error: err.message || "Python worker error" });
      }
    };
  }
  return pyWorker;
}

export function warmupPython(onStatus) {
  const w = ensurePyWorker(onStatus);
  if (!pyReady) {
    w.postMessage({ action: "warmup" });
  } else {
    onStatus?.("ready");
  }
}

export function stopExecution(onStatus) {
  if (activeJsWorker) {
    clearTimeout(activeJsTimer);
    activeJsWorker.terminate();
    activeJsWorker = null;
  }
  if (pyPending && pyWorker) {
    clearTimeout(pyPending.timer);
    const resolve = pyPending.resolve;
    pyPending = null;
    pyWorker.terminate();
    pyWorker = null;
    pyReady = false;
    onStatus?.("stopped");
    resolve({ ok: false, stopped: true, durationMs: 0, error: "Execution stopped by user." });
  }
}

export function runCodeInBrowser({ language, code, stdin = "", timeoutMs = 15000, onStdout, onStderr, onImage, onStatus }) {
  if (language === "javascript") {
    return new Promise((resolve) => {
      if (activeJsWorker) {
        clearTimeout(activeJsTimer);
        activeJsWorker.terminate();
      }
      const blob = new Blob([JS_WORKER_SOURCE], { type: "application/javascript" });
      const url = URL.createObjectURL(blob);
      const worker = new Worker(url);
      URL.revokeObjectURL(url);
      activeJsWorker = worker;
      onStatus?.("running");

      const finish = (result) => {
        clearTimeout(activeJsTimer);
        if (activeJsWorker === worker) activeJsWorker = null;
        worker.terminate();
        onStatus?.("ready");
        resolve(result);
      };

      activeJsTimer = setTimeout(() => {
        const msg = `Execution timed out after ${timeoutMs / 1000}s (possible infinite loop).`;
        onStderr?.(msg + "\n");
        finish({ ok: false, timedOut: true, durationMs: timeoutMs, error: msg });
      }, timeoutMs);

      worker.onmessage = (e) => {
        const msg = e.data;
        if (msg.type === "stdout") onStdout?.(msg.text);
        if (msg.type === "stderr") onStderr?.(msg.text);
        if (msg.type === "done") finish({ ok: msg.ok, durationMs: msg.durationMs, error: msg.error || "" });
      };

      worker.onerror = (err) => {
        const txt = err.message || "JavaScript runtime error";
        onStderr?.(txt + "\n");
        finish({ ok: false, durationMs: 0, error: txt });
      };

      worker.postMessage({ code, stdin });
    });
  }

  return new Promise((resolve) => {
    const worker = ensurePyWorker(onStatus);
    const id = Date.now() + Math.random();
    const pyTimeout = Math.max(timeoutMs, 30000);
    const timer = setTimeout(() => {
      if (pyPending && pyPending.id === id) {
        const msg = `Execution timed out after ${pyTimeout / 1000}s (possible infinite loop).`;
        onStderr?.(msg + "\n");
        stopExecution(onStatus);
        resolve({ ok: false, timedOut: true, durationMs: pyTimeout, error: msg });
      }
    }, pyTimeout);

    pyPending = { id, resolve, onStdout, onStderr, onImage, timer };
    worker.postMessage({ id, action: "run", code, stdin });
  });
}

export function extractErrorLine(stderrText, language) {
  if (!stderrText) return null;
  if (language === "python") {
    const matches = [...stderrText.matchAll(/File "<exec>", line (\d+)/g)];
    if (matches.length) return Number(matches[matches.length - 1][1]);
    const gen = [...stderrText.matchAll(/line (\d+)/gi)];
    if (gen.length) return Number(gen[gen.length - 1][1]);
  } else if (language === "javascript") {
    const match = stderrText.match(/<anonymous>:(\d+):(\d+)/) || stderrText.match(/line (\d+)/i);
    if (match) {
      const n = Number(match[1]);
      return n > 2 ? n - 2 : n;
    }
  } else {
    // Compiler / runtime errors from GCC, Clang, javac, PHP, Go, Rust, Ruby, TypeScript
    const match =
      stderrText.match(/prog\.\w+:(\d+)/i) ||
      stderrText.match(/on line (\d+)/i) ||
      stderrText.match(/line (\d+)/i) ||
      stderrText.match(/:(\d+):\d+:/);
    if (match) return Number(match[1]);
  }
  return null;
}
