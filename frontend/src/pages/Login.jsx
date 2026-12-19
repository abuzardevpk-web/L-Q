import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("student@codetutor.ai");
  const [password, setPassword] = useState("Student123");
  const [error, setError] = useState("");

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    try {
      await login(email, password);
      navigate("/");
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center px-4">
      <form onSubmit={onSubmit} className="card w-full max-w-md space-y-4 p-8">
        <div>
          <h1 className="font-display text-3xl font-bold text-transparent bg-clip-text bg-gradient-to-r from-sky-400 via-indigo-400 to-purple-400">
            Welcome to L&Q AI
          </h1>
          <p className="text-xs uppercase tracking-widest text-sky-400/80 font-mono mt-0.5">Learn & Question</p>
        </div>
        <p className="text-xs text-paper/70 bg-white/5 p-2.5 rounded-xl border border-white/5">
          Student demo: <code className="text-sky-300">student@codetutor.ai</code> / <code className="text-sky-300">Student123</code><br/>
          Admin demo: <code className="text-sky-300">admin@codetutor.ai</code> / <code className="text-sky-300">Admin1234</code>
        </p>
        {error && <p className="text-clay">{error}</p>}
        <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        <button className="btn-gold w-full">Log in</button>
        <p className="text-sm">
          New here?{" "}
          <Link to="/register" className="text-gold">
            Register
          </Link>
        </p>
      </form>
    </div>
  );
}
