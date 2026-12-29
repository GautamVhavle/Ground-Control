/** History - browse, search and review past transcriptions. */

import { useCallback, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Copy, Search, Star, Trash2, X } from "lucide-react";

import { deleteTranscript, fetchHistory, updateFavorite } from "@/services/http";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useConnectionStore } from "@/stores/connection";
import { notify } from "@/stores/notifications";
import { UNKNOWN_MODEL_ID, formatLatencyMs, useModelNames } from "@/hooks/useModelNames";
import type { TranscriptRecord } from "@/types/api";

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatDuration(ms: number): string {
  const s = Math.round(ms / 1000);
  if (s < 60) return `${s}s`;
  return `${Math.floor(s / 60)}m ${s % 60}s`;
}

function ModelChip({ modelId, names }: { modelId: string; names: ReadonlyMap<string, string> }): React.JSX.Element | null {
  if (!modelId || modelId === UNKNOWN_MODEL_ID) return null;
  const label = names.get(modelId) ?? modelId;
  return (
    <span aria-label={`Model: ${label}`} className="rounded bg-white/[0.055] px-1.5 py-0.5 text-[9.5px] text-zinc-400">
      {label}
    </span>
  );
}

function MetaPill({ children }: { children: React.ReactNode }): React.JSX.Element {
  return <span className="rounded bg-white/[0.055] px-2 py-0.5 text-[10px] text-zinc-400">{children}</span>;
}

export function History(): React.JSX.Element {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const queryClient = useQueryClient();
  const modelNames = useModelNames();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [showFavoritesOnly, setShowFavoritesOnly] = useState(false);
  const [selected, setSelected] = useState<TranscriptRecord | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<TranscriptRecord | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["history", backendUrl, page, search, showFavoritesOnly],
    queryFn: () =>
      fetchHistory(
        {
          page,
          page_size: 20,
          search: search || undefined,
          favorite: showFavoritesOnly || undefined,
        },
        backendUrl,
      ),
    placeholderData: (prev) => prev,
  });

  const favoriteMutation = useMutation({
    mutationFn: ({ id, favorite }: { id: number; favorite: boolean }) =>
      updateFavorite(id, favorite, backendUrl),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["history"] }),
    onError: (err: Error) => notify.error("Failed to update", err.message),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => deleteTranscript(id, backendUrl),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["history"] });
      setDeleteTarget(null);
      if (selected?.id === deleteTarget?.id) setSelected(null);
      notify.success("Transcript deleted");
    },
    onError: (err: Error) => notify.error("Failed to delete", err.message),
  });

  const handleSearch = useCallback(() => {
    setSearch(searchInput);
    setPage(1);
  }, [searchInput]);

  const handleClearSearch = useCallback(() => {
    setSearchInput("");
    setSearch("");
    setPage(1);
  }, []);

  const handleCopy = useCallback((text: string) => {
    void navigator.clipboard.writeText(text).then(() => notify.success("Copied to clipboard"));
  }, []);

  const items = data?.items ?? [];
  const totalPages = data?.total_pages ?? 1;

  return (
    <div className="mx-auto flex h-[calc(100vh-56px)] w-full max-w-[980px] flex-col gap-4 py-4">
      <header className="flex shrink-0 items-end justify-between gap-4 px-1">
        <div>
          <h1 className="text-[22px] font-semibold tracking-[-0.025em] text-foreground">History</h1>
          <p className="mt-0.5 text-[13px] text-muted-foreground">
            Browse and search past transcriptions{data && ` · ${data.total} total`}
          </p>
        </div>
      </header>

      <div className="flex shrink-0 items-center gap-2">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500" aria-hidden />
          <Input
            value={searchInput}
            onChange={(e) => setSearchInput(e.currentTarget.value)}
            onKeyDown={(e) => e.key === "Enter" && handleSearch()}
            placeholder="Search transcripts…"
            className="h-8 rounded-lg border-white/[0.07] bg-white/[0.035] pl-9 pr-9 text-xs"
            aria-label="Search transcripts"
          />
          {searchInput && (
            <button
              onClick={handleClearSearch}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-zinc-500 hover:text-zinc-200"
              aria-label="Clear search"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
        <Button
          variant={showFavoritesOnly ? "default" : "outline"}
          size="sm"
          onClick={() => {
            setShowFavoritesOnly((v) => !v);
            setPage(1);
          }}
          aria-pressed={showFavoritesOnly}
          className="h-8 rounded-lg text-[11px]"
        >
          <Star className={`h-3.5 w-3.5 ${showFavoritesOnly ? "fill-current" : ""}`} aria-hidden />
          Favorites
        </Button>
      </div>

      {isLoading && items.length === 0 ? (
        <div className="flex items-center gap-3 py-12 text-xs text-muted-foreground">
          <Spinner size={16} />
          Loading history…
        </div>
      ) : items.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 text-center">
          <Search className="h-8 w-8 text-zinc-700" aria-hidden />
          <p className="text-sm text-zinc-400">No transcripts found</p>
          {search && (
            <Button variant="ghost" size="sm" onClick={handleClearSearch}>
              Clear search
            </Button>
          )}
        </div>
      ) : (
        <div className="settings-group flex min-h-0 flex-1 overflow-hidden">
          <div className="flex w-[310px] shrink-0 flex-col border-r border-white/[0.07] bg-black/[0.06]">
            <div className="min-h-0 flex-1 overflow-y-auto">
              {items.map((t) => {
                const isSelected = selected?.id === t.id;
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setSelected(t)}
                    className={`relative block w-full border-b border-white/[0.055] px-3.5 py-3 text-left transition-colors ${
                      isSelected ? "bg-[#0A84FF]/[0.12]" : "hover:bg-white/[0.035]"
                    }`}
                  >
                    <div className="flex items-start gap-2">
                      <p className="line-clamp-2 flex-1 text-[12px] leading-[1.45] text-zinc-200">
                        {t.corrected_text ?? t.raw_text}
                      </p>
                      {t.favorite && <Star className="mt-0.5 h-3 w-3 shrink-0 fill-[#FFD60A] text-[#FFD60A]" aria-hidden />}
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[10px] text-zinc-500">
                      <span>{formatDate(t.created_at)}</span>
                      <ModelChip modelId={t.speech_model} names={modelNames} />
                      <span>{formatLatencyMs(t.latency_ms)}</span>
                    </div>
                    {isSelected && <span className="absolute inset-y-2 left-0 w-[2px] rounded-full bg-[#0A84FF]" aria-hidden />}
                  </button>
                );
              })}
            </div>
            {totalPages > 1 && (
              <div className="flex shrink-0 items-center justify-center gap-1 border-t border-white/[0.06] py-2">
                <Button
                  size="icon"
                  variant="ghost"
                  className="h-7 w-7"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                  aria-label="Previous page"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </Button>
                <span className="min-w-10 text-center text-[10px] tabular-nums text-zinc-500">
                  {page} / {totalPages}
                </span>
                <Button
                  size="icon"
                  variant="ghost"
                  className="h-7 w-7"
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  disabled={page === totalPages}
                  aria-label="Next page"
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            )}
          </div>

          <div className="min-w-0 flex-1 overflow-y-auto">
            {selected ? (
              <article className="flex h-full flex-col p-5">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <p className="text-[15px] font-semibold text-zinc-100">{formatDate(selected.created_at)}</p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {selected.language && <MetaPill>{selected.language}</MetaPill>}
                      <ModelChip modelId={selected.speech_model} names={modelNames} />
                      <MetaPill>{formatDuration(selected.audio_duration_ms)}</MetaPill>
                      <MetaPill>{formatLatencyMs(selected.latency_ms)} total</MetaPill>
                      {selected.stt_latency_ms !== null && (
                        <MetaPill>{formatLatencyMs(selected.stt_latency_ms)} speech-to-text</MetaPill>
                      )}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-1">
                    <Button
                      size="icon"
                      variant="ghost"
                      className="h-8 w-8"
                      onClick={() => favoriteMutation.mutate({ id: selected.id, favorite: !selected.favorite })}
                      aria-label={selected.favorite ? "Remove from favorites" : "Add to favorites"}
                    >
                      <Star
                        className={`h-4 w-4 ${
                          selected.favorite ? "fill-[#FFD60A] text-[#FFD60A]" : "text-zinc-500"
                        }`}
                      />
                    </Button>
                    <Button
                      size="icon"
                      variant="ghost"
                      className="h-8 w-8 text-zinc-500 hover:text-[#ff6961]"
                      onClick={() => setDeleteTarget(selected)}
                      aria-label="Delete transcript"
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </div>

                <div className="mt-6 flex-1 space-y-6">
                  {selected.corrected_text && (
                    <section>
                      <div className="mb-2 flex items-center justify-between">
                        <h2 className="text-[10px] font-semibold tracking-[0.08em] text-zinc-500">CORRECTED</h2>
                        <Button
                          size="sm"
                          variant="ghost"
                          className="h-6 rounded-md px-2 text-[10px] text-zinc-400"
                          onClick={() => handleCopy(selected.corrected_text ?? "")}
                        >
                          <Copy className="h-3 w-3" aria-hidden />
                          Copy
                        </Button>
                      </div>
                      <p className="whitespace-pre-wrap text-[14px] leading-6 text-zinc-100">{selected.corrected_text}</p>
                    </section>
                  )}
                  <section>
                    <div className="mb-2 flex items-center justify-between">
                      <h2 className="text-[10px] font-semibold tracking-[0.08em] text-zinc-500">RAW TRANSCRIPTION</h2>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="h-6 rounded-md px-2 text-[10px] text-zinc-400"
                        onClick={() => handleCopy(selected.raw_text)}
                      >
                        <Copy className="h-3 w-3" aria-hidden />
                        Copy
                      </Button>
                    </div>
                    <p className="whitespace-pre-wrap text-[13px] leading-6 text-zinc-400">{selected.raw_text}</p>
                  </section>
                  {selected.tags.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {selected.tags.map((tag) => (
                        <span key={tag} className="rounded bg-white/[0.055] px-2 py-0.5 text-[10px] text-zinc-400">
                          {tag}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </article>
            ) : (
              <div className="flex h-full flex-col items-center justify-center gap-2 text-center">
                <div className="grid h-10 w-10 place-items-center rounded-[12px] bg-white/[0.035] text-zinc-600">
                  <Search className="h-4 w-4" aria-hidden />
                </div>
                <p className="text-xs text-zinc-500">Select a transcript to view details</p>
              </div>
            )}
          </div>
        </div>
      )}

      <Dialog open={deleteTarget !== null} onOpenChange={(open) => !open && setDeleteTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete transcript</DialogTitle>
            <DialogDescription>
              This will permanently delete the transcript from {deleteTarget ? formatDate(deleteTarget.created_at) : ""}.
              This cannot be undone.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>Cancel</Button>
            <Button
              variant="destructive"
              onClick={() => deleteTarget && deleteMutation.mutate(deleteTarget.id)}
              disabled={deleteMutation.isPending}
            >
              {deleteMutation.isPending && <Spinner size={14} aria-hidden />}
              Delete
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
