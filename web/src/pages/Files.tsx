import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { getToken } from "../lib/session";
import { Button, Card, Empty, ErrorNote, PageHeader, Spinner } from "../components/ui";
import { cn, formatBytes, formatDate } from "../lib/format";

export function Files() {
  const client = useQueryClient();
  const picker = useRef<HTMLInputElement>(null);
  const [copied, setCopied] = useState(false);

  const attachments = useQuery({
    queryKey: ["attachments"],
    queryFn: api.listAttachments,
  });

  const refresh = () =>
    client.invalidateQueries({ queryKey: ["attachments"] });

  const add = useMutation({
    mutationFn: (file: File) => api.uploadAttachment(file),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.deleteAttachment(id),
    onSuccess: refresh,
  });
  const download = useMutation({
    mutationFn: (id: string) => api.downloadAttachment(id),
    onSuccess: ({ url }) => {
      // A short-lived link straight to storage: let the browser take it.
      window.open(url, "_blank", "noopener,noreferrer");
    },
  });

  async function copyToken() {
    const token = getToken();
    if (!token) return;
    await navigator.clipboard.writeText(token);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <>
      <PageHeader
        title="Files"
        subtitle="Kept as they are, never read by a model."
        action={
          <Button
            variant="outline"
            disabled={add.isPending}
            onClick={() => picker.current?.click()}
          >
            Upload a file
          </Button>
        }
      />

      <input
        ref={picker}
        type="file"
        className="hidden"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) add.mutate(file);
          event.target.value = "";
        }}
      />

      <div className="mb-5 flex flex-col gap-3">
        {add.isPending && <Spinner label="Uploading" />}
        <ErrorNote error={add.error} />
        <ErrorNote error={remove.error} />
        <ErrorNote error={download.error} />
      </div>

      <Card className="overflow-hidden">
        {attachments.isPending && (
          <div className="px-5 py-6">
            <Spinner label="Loading" />
          </div>
        )}
        <ErrorNote error={attachments.error} />

        {attachments.data?.length === 0 && (
          <Empty title="No files">
            Anything here is stored and handed back on request. Material you
            want read and indexed belongs in the Library instead.
          </Empty>
        )}

        {attachments.data && attachments.data.length > 0 && (
          <ul className="divide-y divide-ink-100">
            {attachments.data.map((file) => (
              <li key={file.id} className="flex items-center gap-4 px-5 py-3.5">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm text-ink-800">
                    {file.filename}
                  </p>
                  <p className="mt-0.5 text-xs text-ink-400">
                    {formatBytes(file.size_bytes)} · {file.content_type} ·{" "}
                    {formatDate(file.created_at)}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={download.isPending}
                  onClick={() => download.mutate(file.id)}
                >
                  Download
                </Button>
                <Button
                  size="sm"
                  variant="danger"
                  disabled={remove.isPending}
                  onClick={() => remove.mutate(file.id)}
                >
                  Delete
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="mt-6 p-6">
        <h2 className="text-sm font-semibold text-ink-900">Workspace token</h2>
        <p className="mt-1 text-sm text-ink-500">
          The API issued this once and will not show it again. It is the only
          way back into this workspace, so keep a copy somewhere safe.
        </p>
        <div className="mt-4 flex items-center gap-2">
          <code
            className={cn(
              "min-w-0 flex-1 truncate rounded-xl bg-ink-100 px-3 py-2",
              "font-mono text-xs text-ink-600",
            )}
          >
            {/* Shown only as far as it takes to tell one token from another. */}
            {getToken()?.slice(0, 12)}
            <span className="text-ink-400">…</span>
          </code>
          <Button variant="outline" size="sm" onClick={copyToken}>
            {copied ? "Copied" : "Copy"}
          </Button>
        </div>
      </Card>
    </>
  );
}
