import { useState } from "react";
import { toast } from "sonner";
import { Send } from "lucide-react";
import { API, apiClient, errMsg } from "@/lib/api";

export default function Contact() {
  const [form, setForm] = useState({ name: "", email: "", subject: "", message: "", website: "" });
  const [busy, setBusy] = useState(false);
  const change = (e) => setForm((v) => ({ ...v, [e.target.name]: e.target.value }));
  const submit = async (e) => {
    e.preventDefault(); setBusy(true);
    try {
      const { website, ...visible } = form;
      await apiClient.post(`${API}/contact`, { ...visible, website });
      toast.success("Your message has been sent.");
      setForm({ name: "", email: "", subject: "", message: "", website: "" });
    } catch (error) { toast.error(errMsg(error)); }
    finally { setBusy(false); }
  };
  const field = "w-full mt-2 rounded-xl bg-slate-900 border border-slate-700 px-4 py-3 text-white outline-none focus:border-cyan-400";
  return <div className="max-w-2xl mx-auto px-4 sm:px-8 pt-14">
    <p className="overline-label">Get in touch</p><h1 className="text-4xl font-extrabold mt-2">Contact <span className="text-gradient">DarkShield</span></h1>
    <p className="text-slate-400 mt-3">Have a question or feedback? Send us a message.</p>
    <form onSubmit={submit} className="glass rounded-3xl p-6 sm:p-8 mt-8 space-y-5">
      <div><label className="text-sm text-slate-300">Name *</label><input className={field} name="name" value={form.name} onChange={change} maxLength={100} required /></div>
      <div><label className="text-sm text-slate-300">Email *</label><input className={field} type="email" name="email" value={form.email} onChange={change} maxLength={254} required /></div>
      <div><label className="text-sm text-slate-300">Subject</label><input className={field} name="subject" value={form.subject} onChange={change} maxLength={150} /></div>
      <div><label className="text-sm text-slate-300">Message *</label><textarea className={field} name="message" value={form.message} onChange={change} rows={5} maxLength={1000} required /><p className="text-xs text-slate-500 text-right">{form.message.length}/1000</p></div>
      <div className="hidden" aria-hidden="true"><label>Leave this field empty</label><input tabIndex={-1} autoComplete="off" name="website" value={form.website} onChange={change} /></div>
      <p className="text-xs text-slate-400">Your name and email are used only to reply to you.</p>
      <button disabled={busy} className="btn-glow rounded-full px-6 py-3 font-semibold inline-flex items-center gap-2 disabled:opacity-50"><Send className="w-4 h-4" />{busy ? "Sending…" : "Send message"}</button>
    </form>
  </div>;
}
