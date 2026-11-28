"use client";

import Link from "next/link";
import { use, useCallback, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { api, errorMessage, fmtDate, RANK, type Doc } from "@/lib/api";
import { useWorkspace, wsBase } from "@/lib/useWorkspace";

async function sha256Hex(file: File): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, "0")).join("");
}

export default function DocumentPage({ params }: { params: Promise<{ workspaceId: string; documentId: string }> }) {
  const { workspaceId, documentId } = use(params);
  const { workspace, error, setError } = useWorkspace(workspaceId);
  const [doc, setDoc] = useState<Doc | null>(null);
  const [newFile, setNewFile] = useState<File | null>(null);
  const url = `${wsBase(workspaceId)}/documents/${encodeURIComponent(documentId)}`;

  const load = useCallback(() => {
    api<Doc>(url).then(setDoc).catch((e) => setError(errorMessage(e)));
  }, [url, setError]);
  useEffect(load, [load]);

  async function uploadVersion(e: React.FormEvent) {
    e.preventDefault();
    if (!newFile) return;
    try {
      const fd = new FormData();
      fd.append("file", newFile);
      fd.append("sha256", await sha256Hex(newFile));  // checksum computed in the browser
      await api(`${url}/versions`, { method: "POST", body: fd });
      setNewFile(null); load();
    } catch (err) { setError(errorMessage(err)); }
  }

  async function sign() {
    try { await api(`${url}/sign`, { method: "POST" }); load(); }
    catch (e) { setError(errorMessage(e)); }
  }

  const role = workspace?.role;
  const canUpload = !!role && RANK[role] >= RANK.member;
  const canSign = !!role && RANK[role] >= RANK.manager;

  return (
    <Shell workspace={workspace}>
      <Link href={`/workspaces/${encodeURIComponent(workspaceId)}`} className="text-sm text-blue-700 hover:underline">← All documents</Link>
      {error && <p className="error my-4" role="alert">{error}</p>}
      {doc && (
        <div className="mt-4 grid gap-6 lg:grid-cols-3">
          <section className="card lg:col-span-2">
            <div className="mb-4 flex items-start justify-between gap-3">
              <div><h1>{doc.title}</h1><p className="text-sm capitalize text-slate-500">{doc.category} · v{doc.current_version_no}</p></div>
              {doc.verified ? <span className="rounded bg-emerald-50 px-3 py-1 text-sm text-emerald-800">✓ Signed &amp; verified</span>
                : doc.signed ? <span className="rounded bg-amber-50 px-3 py-1 text-sm text-amber-800">Signature invalid</span>
                : <span className="rounded bg-slate-100 px-3 py-1 text-sm text-slate-600">Unsigned</span>}
            </div>
            <a className="btn-quiet" href={doc.download_url}>Download current version</a>
            <h2 className="mb-2 mt-6">Versions</h2>
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-slate-500"><tr><th className="py-2">Version</th><th className="py-2">File</th><th className="py-2">Size</th><th className="py-2">Checksum</th><th className="py-2">When</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {doc.versions?.map((v) => (
                  <tr key={v.id}><td className="py-2">v{v.version_no}</td><td className="py-2">{v.filename}</td>
                    <td className="py-2">{Math.max(1, Math.round(v.size / 1024))} KB</td>
                    <td className="py-2 font-mono text-xs text-slate-500">{v.sha256.slice(0, 12)}…</td>
                    <td className="py-2 text-slate-500">{fmtDate(v.created_at)}</td></tr>
                ))}
              </tbody>
            </table>
          </section>
          <section className="card space-y-4">
            {canSign && <div><h2 className="mb-2">Sign-off</h2>
              <button className="btn w-full justify-center" onClick={sign}>{doc.signed ? "Re-sign current version" : "Sign document"}</button>
              {doc.signed && doc.signed_at && <p className="mt-2 text-xs text-slate-500">Signed {fmtDate(doc.signed_at)}.</p>}</div>}
            {canUpload && <form onSubmit={uploadVersion}><h2 className="mb-2">New version</h2>
              <input className="input" type="file" required accept=".pdf,.txt,.png,.jpg,.jpeg" onChange={(e) => setNewFile(e.target.files?.[0] ?? null)} aria-label="New version file" />
              <button className="btn mt-2 w-full justify-center">Upload new version</button></form>}
          </section>
        </div>
      )}
    </Shell>
  );
}
