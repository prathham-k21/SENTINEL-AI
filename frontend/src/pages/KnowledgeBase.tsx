import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  FileUp,
  Search,
  Trash2,
} from "lucide-react";
import { EmptyState } from "../components/common/EmptyState";
import { SectionCard } from "../components/common/SectionCard";
import {
  deleteKnowledgeDocument,
  extractApiErrorMessage,
  fetchKnowledgeDocuments,
  searchKnowledgeBase,
  uploadKnowledgeDocument,
} from "../services/api";
import type {
  KnowledgeDocumentRead,
  KnowledgeSearchHit,
} from "../types/knowledgeBase";
import { formatTimestamp } from "../utils/formatters";

const SUPPORTED_KB_EXTENSIONS = [".txt", ".md", ".pdf"];

export function KnowledgeBase() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState<boolean>(false);
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadedDoc, setUploadedDoc] = useState<KnowledgeDocumentRead | null>(null);

  const [documents, setDocuments] = useState<KnowledgeDocumentRead[]>([]);
  const [docsLoading, setDocsLoading] = useState<boolean>(true);
  const [docsError, setDocsError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const [query, setQuery] = useState<string>("");
  const [topK, setTopK] = useState<number>(5);
  const [searching, setSearching] = useState<boolean>(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [searchResults, setSearchResults] = useState<KnowledgeSearchHit[] | null>(null);

  const loadDocuments = useCallback(async () => {
    setDocsLoading(true);
    setDocsError(null);
    try {
      const resp = await fetchKnowledgeDocuments({ limit: 50, offset: 0 });
      setDocuments(resp.items);
    } catch (err) {
      setDocsError(extractApiErrorMessage(err, "Failed to load knowledge documents."));
    } finally {
      setDocsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  async function handleUpload(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedFile) return;

    setUploading(true);
    setUploadProgress(0);
    setUploadError(null);
    setUploadedDoc(null);

    try {
      const doc = await uploadKnowledgeDocument(selectedFile, setUploadProgress);
      setUploadedDoc(doc);
      setSelectedFile(null);
      await loadDocuments();
    } catch (err) {
      setUploadError(extractApiErrorMessage(err, "Knowledge document upload failed."));
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(documentId: string) {
    setDeletingId(documentId);
    setDocsError(null);
    try {
      await deleteKnowledgeDocument(documentId);
      setDocuments((prev) => prev.filter((doc) => doc.id !== documentId));
      if (uploadedDoc?.id === documentId) {
        setUploadedDoc(null);
      }
      setSearchResults((prev) =>
        prev ? prev.filter((hit) => hit.document_id !== documentId) : null
      );
    } catch (err) {
      setDocsError(extractApiErrorMessage(err, "Failed to delete document."));
    } finally {
      setDeletingId(null);
    }
  }

  async function handleSearch(event: React.FormEvent) {
    event.preventDefault();
    if (!query.trim()) {
      setSearchError("Please enter a technical search query.");
      return;
    }

    setSearching(true);
    setSearchError(null);
    try {
      const resp = await searchKnowledgeBase(query.trim(), topK);
      setSearchResults(resp.results);
    } catch (err) {
      setSearchError(extractApiErrorMessage(err, "Semantic search failed."));
    } finally {
      setSearching(false);
    }
  }

  return (
    <div className="space-y-6">
      <SectionCard
        title="Upload Knowledge Document"
        subtitle={`Supported formats: ${SUPPORTED_KB_EXTENSIONS.join(", ")} · Chunked and indexed into Qdrant`}
      >
        <form onSubmit={(e) => void handleUpload(e)} className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex flex-1 cursor-pointer items-center gap-3 rounded-lg border border-dashed border-borderSubtle bg-panel px-4 py-3 text-xs text-slate-300 hover:border-sky-500/50">
              <FileUp className="h-4 w-4 shrink-0 text-sky-400" aria-hidden="true" />
              <span className="truncate">
                {selectedFile ? selectedFile.name : "Choose a .txt, .md, or .pdf runbook"}
              </span>
              <input
                type="file"
                accept={SUPPORTED_KB_EXTENSIONS.join(",")}
                onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                className="sr-only"
              />
            </label>

            <button
              type="submit"
              disabled={!selectedFile || uploading}
              className="rounded-lg bg-sky-500 px-4 py-2.5 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {uploading ? `Indexing (${uploadProgress}%)` : "Upload & Index"}
            </button>
          </div>

          {uploading ? (
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-panel">
              <div
                className="h-full bg-sky-400 transition-all"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
          ) : null}

          {uploadError ? (
            <div className="flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" aria-hidden="true" />
              <span>{uploadError}</span>
            </div>
          ) : null}

          {uploadedDoc ? (
            <div className="flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-100">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
              <span>
                Indexed <span className="font-mono">{uploadedDoc.filename}</span> (
                {uploadedDoc.chunk_count} chunk{uploadedDoc.chunk_count === 1 ? "" : "s"}, status:{" "}
                {uploadedDoc.processing_status})
              </span>
            </div>
          ) : null}
        </form>
      </SectionCard>

      <SectionCard
        title="Semantic Knowledge Search"
        subtitle="Query indexed runbooks and postmortems using cosine vector similarity"
      >
        <form onSubmit={(e) => void handleSearch(e)} className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative flex-1">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search troubleshooting guides, e.g. database connection pool exhausted..."
                aria-label="Semantic search query"
                className="w-full rounded-lg border border-borderSubtle bg-panel py-2.5 pl-9 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>

            <select
              aria-label="Top K results"
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="rounded-lg border border-borderSubtle bg-panel px-2.5 py-2.5 text-xs text-slate-200"
            >
              {[3, 5, 10].map((k) => (
                <option key={k} value={k}>
                  Top {k}
                </option>
              ))}
            </select>

            <button
              type="submit"
              disabled={searching}
              className="rounded-lg border border-sky-500/40 bg-sky-500/15 px-4 py-2.5 text-xs font-semibold text-sky-300 hover:bg-sky-500/25 disabled:opacity-50"
            >
              {searching ? "Searching..." : "Search"}
            </button>
          </div>

          {searchError ? (
            <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
              {searchError}
            </p>
          ) : null}

          {searchResults !== null ? (
            searchResults.length === 0 ? (
              <EmptyState
                icon={<Search className="h-5 w-5" />}
                title="No matching knowledge chunks"
                description="Try broadening your query or indexing relevant runbooks above."
              />
            ) : (
              <ul className="space-y-3">
                {searchResults.map((hit) => (
                  <li
                    key={`${hit.document_id}-${hit.chunk_index}`}
                    className="rounded-lg border border-borderSubtle bg-panel p-4 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-medium text-sky-300">{hit.filename}</span>
                        <span className="rounded border border-borderSubtle bg-canvas px-1.5 py-0.5 font-mono text-[11px] text-slate-400">
                          chunk #{hit.chunk_index}
                        </span>
                      </div>
                      <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-mono text-[11px] text-emerald-300">
                        score: {hit.similarity_score.toFixed(4)}
                      </span>
                    </div>
                    <p className="mt-2 whitespace-pre-wrap leading-relaxed text-slate-200">
                      {hit.chunk_text}
                    </p>
                    <p className="mt-2 font-mono text-[11px] text-slate-500">
                      doc_id: {hit.document_id}
                    </p>
                  </li>
                ))}
              </ul>
            )
          ) : null}
        </form>
      </SectionCard>

      <SectionCard
        title="Indexed Knowledge Documents"
        subtitle="Manage operational runbooks stored in PostgreSQL and Qdrant"
      >
        {docsError ? (
          <p className="mb-3 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
            {docsError}
          </p>
        ) : null}

        {docsLoading && documents.length === 0 ? (
          <p className="py-6 text-center text-xs text-slate-400">Loading documents...</p>
        ) : documents.length === 0 ? (
          <EmptyState
            icon={<BookOpen className="h-5 w-5" />}
            title="No knowledge documents indexed"
            description="Upload .txt, .md, or .pdf runbooks above to enable semantic troubleshooting retrieval."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-borderSubtle text-[11px] uppercase text-slate-400">
                <tr>
                  <th className="py-2 pr-4">Filename</th>
                  <th className="py-2 pr-4">Type</th>
                  <th className="py-2 pr-4">Chunks</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Uploaded</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-borderSubtle">
                {documents.map((doc) => (
                  <tr key={doc.id} className="hover:bg-panel/60">
                    <td className="py-2.5 pr-4 font-mono text-slate-100">{doc.filename}</td>
                    <td className="py-2.5 pr-4 font-mono text-slate-400">.{doc.document_type}</td>
                    <td className="py-2.5 pr-4 font-mono text-slate-200">{doc.chunk_count}</td>
                    <td className="py-2.5 pr-4">
                      <span
                        className={`rounded border px-2 py-0.5 font-mono text-[11px] ${
                          doc.processing_status === "indexed"
                            ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                            : doc.processing_status === "failed"
                              ? "border-rose-500/30 bg-rose-500/10 text-rose-300"
                              : "border-amber-500/30 bg-amber-500/10 text-amber-300"
                        }`}
                      >
                        {doc.processing_status}
                      </span>
                    </td>
                    <td className="py-2.5 pr-4 text-slate-400">
                      {formatTimestamp(doc.created_at)}
                    </td>
                    <td className="py-2.5 text-right">
                      <button
                        type="button"
                        disabled={deletingId === doc.id}
                        onClick={() => void handleDelete(doc.id)}
                        aria-label={`Delete ${doc.filename}`}
                        className="inline-flex items-center gap-1 rounded border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-[11px] font-medium text-rose-300 hover:bg-rose-500/20 disabled:opacity-50"
                      >
                        <Trash2 className="h-3 w-3" aria-hidden="true" />
                        <span>{deletingId === doc.id ? "Deleting..." : "Delete"}</span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>
    </div>
  );
}
