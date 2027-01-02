import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Badge, Button, Card, Empty, ErrorNote, PageHeader, Spinner } from "../components/ui";
import { cn, formatDate } from "../lib/format";

// Kept in step with SOURCE_TYPES on the server: a type the API refuses is
// better refused by the file picker than after the upload is accepted.
const ACCEPT = [
  ".pdf,.docx,.pptx,.txt,.md,.markdown",
  ".png,.jpg,.jpeg,.webp,.gif",
  ".wav,.mp3,.flac,.m4a,.ogg,.webm,.aac",
  ".mp4,.mov,.mpeg,.mpg",
].join(",");

export function Library() {
  const client = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const [url, setUrl] = useState("");
  const [dragging, setDragging] = useState(false);

  const sources = useQuery({ queryKey: ["sources"], queryFn: api.listSources });

  function refresh() {
    client.invalidateQueries({ queryKey: ["sources"] });
    // New material makes the saved quiz and mind map stale; the server clears
    // the blueprint for the same reason.
    client.invalidateQueries({ queryKey: ["quiz"] });
    client.invalidateQueries({ queryKey: ["mind-map"] });
  }

  const uploadFile = useMutation({
    mutationFn: (file: File) => api.uploadSource(file),
    onSuccess: refresh,
  });

  const addUrl = useMutation({
    mutationFn: () => api.addUrl(url.trim()),
    onSuccess: () => {
      setUrl("");
      refresh();
    },
  });

  const busy = uploadFile.isPending || addUrl.isPending;

  return (
    <>
      <PageHeader
        title="Material"
        subtitle="Everything a quiz, a mind map or an answer can be built from."
      />

      <div className="grid gap-5 lg:grid-cols-2">
        <Card
          className={cn(
            "p-6 transition",
            dragging && "border-brand-400 bg-brand-50",
          )}
          // A drop is the same upload the picker does; the drag handlers only
          // stop the browser opening the file in a tab.
        >
          <div
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);
              const file = event.dataTransfer.files?.[0];
              if (file) uploadFile.mutate(file);
            }}
          >
            <h2 className="text-sm font-semibold text-ink-900">
              Upload a file
            </h2>
            <p className="mt-1 text-sm text-ink-500">
              Documents, slides, images, recordings and video. Dropping one here
              works too.
            </p>
            <input
              ref={fileInput}
              type="file"
              accept={ACCEPT}
              className="hidden"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) uploadFile.mutate(file);
                event.target.value = "";
              }}
            />
            <Button
              className="mt-4"
              variant="outline"
              disabled={busy}
              onClick={() => fileInput.current?.click()}
            >
              Choose a file
            </Button>
            {uploadFile.isPending && (
              <div className="mt-4">
                <Spinner label="Reading the file. A recording takes a while." />
              </div>
            )}
            <div className="mt-4">
              <ErrorNote error={uploadFile.error} />
            </div>
          </div>
        </Card>

        <Card className="p-6">
          <h2 className="text-sm font-semibold text-ink-900">Add a link</h2>
          <p className="mt-1 text-sm text-ink-500">
            A page is read as text. A link ending in a file type we can read is
            downloaded and read as that type.
          </p>
          <form
            className="mt-4 flex gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              if (url.trim()) addUrl.mutate();
            }}
          >
            <input
              value={url}
              onChange={(event) => setUrl(event.target.value)}
              placeholder="example.com/notes.pdf"
              className={cn(
                "min-w-0 flex-1 rounded-xl border border-ink-200 px-3 py-2",
                "text-sm outline-none focus:border-brand-400",
                "focus:ring-2 focus:ring-brand-100",
              )}
            />
            <Button type="submit" disabled={busy || !url.trim()}>
              Add
            </Button>
          </form>
          {addUrl.isPending && (
            <div className="mt-4">
              <Spinner label="Fetching the link" />
            </div>
          )}
          <div className="mt-4">
            <ErrorNote error={addUrl.error} />
          </div>
        </Card>
      </div>

      <Card className="mt-6 overflow-hidden">
        <div className="border-b border-ink-200 px-5 py-3">
          <h2 className="text-sm font-semibold text-ink-900">
            Material{" "}
            {sources.data && (
              <span className="font-normal text-ink-400">
                ({sources.data.length})
              </span>
            )}
          </h2>
        </div>

        {sources.isPending && (
          <div className="px-5 py-6">
            <Spinner label="Loading" />
          </div>
        )}
        <ErrorNote error={sources.error} />

        {sources.data?.length === 0 && (
          <Empty title="Nothing here yet">
            Add a file or a link above. Until there is material, a quiz cannot
            be generated and chat has nothing to answer from.
          </Empty>
        )}

        {sources.data && sources.data.length > 0 && (
          <ul className="divide-y divide-ink-100">
            {sources.data.map((source) => (
              <li
                key={source.id}
                className="flex items-center gap-4 px-5 py-3.5"
              >
                <Badge kind={source.source_type} />
                <span className="min-w-0 flex-1 truncate text-sm text-ink-800">
                  {source.filename}
                </span>
                <span className="shrink-0 text-xs text-ink-400">
                  {formatDate(source.created_at)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}
