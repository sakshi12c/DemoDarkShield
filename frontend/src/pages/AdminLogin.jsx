import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { ShieldCheck, LogIn } from "lucide-react";
import axios from "axios";
import { API, errMsg, getClientId } from "@/lib/api";

export default function AdminLogin() {
  const [email, setEmail] = useState(""); const [password, setPassword] = useState(""); const [busy, setBusy] = useState(false); const nav = useNavigate();
  const submit = async (e) => { e.preventDefault(); setBusy(true); try { const r = await axios.post(`${API}/admin/login`, { email, password }, { headers: { "X-Client-Id": getClientId() } }); localStorage.setItem("ds_admin_token", r.data.access_token); nav("/admin", { replace: true }); } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); } };
  return <div className="min-h-[75vh] grid place-items-center px-4"><form onSubmit={submit} className="glass rounded-3xl p-8 w-full max-w-md">
    <ShieldCheck className="w-10 h-10 text-cyan-400"/><p className="overline-label mt-5">Restricted access</p><h1 className="text-3xl font-extrabold mt-2">Admin Login</h1><p className="text-slate-400 text-sm mt-2">Sign in with the administrator credentials configured on the server.</p>
    <label className="block text-sm mt-6">Admin email<input className="w-full mt-2 rounded-xl bg-slate-900 border border-slate-700 p-3" type="email" required value={email} onChange={e=>setEmail(e.target.value)}/></label>
    <label className="block text-sm mt-4">Password<input className="w-full mt-2 rounded-xl bg-slate-900 border border-slate-700 p-3" type="password" required value={password} onChange={e=>setPassword(e.target.value)}/></label>
    <button disabled={busy} className="btn-glow mt-6 w-full rounded-full py-3 font-semibold inline-flex items-center justify-center gap-2"><LogIn className="w-4 h-4"/>{busy ? "Signing in…" : "Sign in"}</button>
  </form></div>;
}
