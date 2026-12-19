import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";

export default function Profile() {
  const { user, refresh } = useAuth();
  const [name, setName] = useState(user.name);
  const [level, setLevel] = useState(user.learner_level);
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");

  async function save(e) {
    e.preventDefault();
    const body = { name, learner_level: level };
    if (password) body.password = password;
    await api("/api/auth/profile", { method: "PUT", body: JSON.stringify(body) });
    await refresh();
    setPassword("");
    setMessage("Saved.");
  }

  return (
    <form onSubmit={save} className="card mx-auto max-w-lg space-y-4 p-8">
      <h1 className="font-display text-3xl text-gold">Profile</h1>
      <p className="text-sm text-paper/70">
        {user.email} · {user.role}
      </p>
      {message && <p className="text-sage">{message}</p>}
      <label className="block text-sm">Name</label>
      <input className="input" value={name} onChange={(e) => setName(e.target.value)} />
      {user.role === "student" && (
        <>
          <label className="block text-sm">Learner level</label>
          <select className="input" value={level} onChange={(e) => setLevel(e.target.value)}>
            <option value="beginner">Beginner</option>
            <option value="intermediate">Intermediate</option>
            <option value="advanced">Advanced</option>
          </select>
        </>
      )}
      <label className="block text-sm">New password</label>
      <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
      <button className="btn-gold">Save</button>
    </form>
  );
}
