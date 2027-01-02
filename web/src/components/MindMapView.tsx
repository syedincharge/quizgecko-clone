import { useEffect, useId, useRef, useState } from "react";
import mermaid from "mermaid";
import { Button, Card } from "./ui";

mermaid.initialize({
  startOnLoad: false,
  securityLevel: "strict", // the diagram is model output: no scripts, no HTML
  theme: "base",
  // Matches the dark surface the diagram is drawn on. A model's own style
  // directives still win, which is deliberate: it colours its branches to tell
  // them apart, and those colours carry meaning these defaults do not.
  themeVariables: {
    background: "#1d1733",
    primaryColor: "#2a1f52",
    primaryBorderColor: "#4c3a91",
    primaryTextColor: "#f6f4ff",
    secondaryColor: "#251e3f",
    tertiaryColor: "#1d1733",
    lineColor: "#6c5f99",
    textColor: "#e4e0f2",
    mainBkg: "#2a1f52",
    nodeBorder: "#4c3a91",
    clusterBkg: "#1d1733",
    edgeLabelBackground: "#251e3f",
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif",
  },
});

export function MindMapView({ code }: { code: string }) {
  const id = useId().replace(/:/g, "");
  const host = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [showSource, setShowSource] = useState(false);

  useEffect(() => {
    let current = true;

    // The diagram is written by a model, so it can be invalid. Rendering it is
    // allowed to fail without taking the page with it. `failed` is only ever
    // set from these handlers, never synchronously here, so a re-render is
    // not started before the render that this effect belongs to has settled.
    mermaid
      .render(`mind-map-${id}`, code)
      .then(({ svg }) => {
        if (!current || !host.current) return;
        setFailed(null); // a newly valid diagram clears an earlier complaint
        host.current.innerHTML = svg;
        const drawn = host.current.querySelector("svg");
        if (drawn) {
          drawn.removeAttribute("height");
          drawn.style.maxWidth = "100%";
        }
      })
      .catch((error: unknown) => {
        if (!current) return;
        setFailed(error instanceof Error ? error.message : String(error));
        // mermaid leaves its failed attempt in the document.
        document.getElementById(`dmind-map-${id}`)?.remove();
      });

    return () => {
      current = false;
    };
  }, [code, id]);

  return (
    <Card className="overflow-hidden">
      {failed ? (
        <div className="px-5 py-5">
          <p className="text-sm font-medium text-ink-800">
            This diagram could not be drawn.
          </p>
          <p className="mt-1 text-sm text-ink-500">
            The model wrote Mermaid that the renderer rejected: {failed}
          </p>
          <p className="mt-2 text-sm text-ink-500">
            Generating the mind map again usually produces a valid one.
          </p>
        </div>
      ) : (
        <div ref={host} className="overflow-x-auto px-5 py-6" />
      )}

      <div className="border-t border-ink-200 px-5 py-3">
        <Button
          size="sm"
          variant="ghost"
          onClick={() => setShowSource((open) => !open)}
        >
          {showSource ? "Hide" : "Show"} Mermaid source
        </Button>
        {showSource && (
          <pre
            className="prose-plain mt-3 rounded-xl bg-ink-900 p-4 text-xs
              text-ink-100"
          >
            {code}
          </pre>
        )}
      </div>
    </Card>
  );
}
