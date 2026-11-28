"use client";

import Link from "next/link";
import { use, useCallback, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { api, errorMessage, fmtDate, RANK, type Doc } from "@/lib/api";
import { useWorkspace, wsBase } from "@/lib/useWorkspace";

const CATEGORIES = ["contract", "policy", "report", "invoice", "agreement", "other"];
const label = (c: string) => c.charAt(0).toUpperCase() + c.slice(1);

export default function DocumentsPage({ params }: { params: Promise<{ workspaceId: string }> }) {
  const { workspaceId } = use(params);
  const { workspace, error, setError } = useWorkspace(workspaceId);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [category, setCategory] = useState("");
  const [uploading, setUploading] = useState(false);
  const [form, setForm] = useState({ title: "", category: "contract" });
  const [file, setFile] = useState<File | null>(null);
  const base = wsBase(workspaceId);

  const load = useCallback(() => {
    api<Doc[]>(`${base}/documents${category ? `?category=${category}` : ""}`).then(setDocs).catch((e) => setError(errorMessage(e)));
  }, [base, category, setError]);
  useEffect(load, [load]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    fd.append("title", form.title);
    fd.append("category", form.category);
    try {
      await api(`${base}/documents`, { method: "POST", body: fd });
      setForm({ title: "", category: "contract" }); setFile(null); setUploading(false); load();
    } catch (err) { setError(errorMessage(err)); }
  }

  const canUpload = workspace && RANK[workspace.role] >= RANK.member;

  return (
    <Shell workspace={workspace}>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h1>Documents</h1>
        <div className="flex items-center gap-3">
          <select className="input w-auto" value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Category">
            <option value="">All categories</option>{CATEGORIES.map((c) => <option key={c} value={c}>{label(c)}</option>)}
          </select>
          {canUpload && <button className="btn" onClick={() => setUploading((v) => !v)}>New document</button>}
        </div>
      </div>
      {error && <p className="error mb-4" role="alert">{error}</p>}
      {uploading && (
        <form onSubmit={create} className="card mb-6 grid gap-3 sm:grid-cols-2">
          <input className="input sm:col-span-2" required maxLength={200} placeholder="Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} aria-label="Title" />
          <select className="input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} aria-label="Category">
            {CATEGORIES.map((c) => <option key={c} value={c}>{label(c)}</option>)}
          </select>
          <input className="input" type="file" required accept=".pdf,.txt,.png,.jpg,.jpeg" onChange={(e) => setFile(e.target.files?.[0] ?? null)} aria-label="File" />
          <button className="btn sm:col-span-2 justify-center">Upload document</button>
        </form>
      )}
      <div className="card overflow-x-auto p-0">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-slate-500">
            <tr><th className="px-4 py-2">Title</th><th className="px-4 py-2">Category</th><th className="px-4 py-2">Version</th><th className="px-4 py-2">Status</th><th className="px-4 py-2">Created</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {docs.map((d) => (
              <tr key={d.id}>
                <td className="px-4 py-2"><Link className="font-medium text-blue-700 hover:underline" href={`/workspaces/${encodeURIComponent(workspaceId)}/documents/${encodeURIComponent(d.id)}`}>{d.title}</Link></td>
                <td className="px-4 py-2">{label(d.category)}</td>
                <td className="px-4 py-2 text-slate-600">v{d.current_version_no}</td>
                <td className="px-4 py-2">
                  {d.verified ? <span className="rounded bg-emerald-50 px-2 py-0.5 text-xs text-emerald-800">✓ Signed</span>
                    : d.signed ? <span className="rounded bg-amber-50 px-2 py-0.5 text-xs text-amber-800">Signature invalid</span>
                    : <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">Unsigned</span>}
                </td>
                <td className="px-4 py-2 text-slate-500">{fmtDate(d.created_at)}</td>
              </tr>
            ))}
            {docs.length === 0 && <tr><td colSpan={5} className="px-4 py-6 text-center text-slate-500">No documents.</td></tr>}
          </tbody>
        </table>
      </div>
    </Shell>
  );
}
