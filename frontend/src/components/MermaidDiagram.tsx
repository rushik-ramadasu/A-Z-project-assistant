import { useEffect, useId, useState } from "react";
import mermaid from "mermaid";
import { Copy, Download } from "lucide-react";
import { api } from "../api/client";

interface MermaidDiagramProps {
  projectId: string;
  title: string;
  code: string;
  theme: "dark" | "light";
}

function sanitizeSvg(raw: string): string {
  return raw
    .replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, "")
    .replace(/<(iframe|object|embed|applet)\b[^>]*>[\s\S]*?<\/\1>/gi, "")
    .replace(/<(iframe|object|embed|applet|link)\b[^>]*\/?>/gi, "")
    .replace(/\s+on[a-z]+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/gi, "")
    .replace(/javascript\s*:/gi, "");
}

export function MermaidDiagram({ projectId, title, code, theme }: MermaidDiagramProps) {
  const rawId = useId();
  const safeId = `mmd-${rawId.replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [svg, setSvg] = useState<string>("");
  const [source, setSource] = useState<string>("loading");
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setSvg("");
    setSource("loading");
    setError(null);

    async function renderLocal() {
      mermaid.initialize({
        startOnLoad: false,
        theme: theme === "dark" ? "dark" : "default",
        securityLevel: "strict",
        fontFamily: '"IBM Plex Sans", system-ui, sans-serif',
      });
      try {
        const res = await mermaid.render(`${safeId}-${Date.now()}`, code);
        if (!cancelled) {
          setSvg(sanitizeSvg(res.svg));
          setSource("local mermaid.js");
          setError(null);
        }
      } catch {
        if (!cancelled) {
          setSvg("");
          setSource("raw");
          setError("Could not render diagram preview; raw Mermaid code shown below.");
        }
      }
    }

    // Try public rendering API (Kroki.io / mermaid.ink) first, fallback to local mermaid.js
    api
      .renderBlueprintDiagram(projectId, code)
      .then((res) => {
        if (cancelled) return;
        if (res.svg && res.svg.includes("<svg")) {
          setSvg(sanitizeSvg(res.svg));
          setSource(res.source);
        } else {
          renderLocal();
        }
      })
      .catch(() => {
        if (!cancelled) renderLocal();
      });

    return () => {
      cancelled = true;
    };
  }, [projectId, code, theme, safeId]);

  function handleCopy() {
    navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  function handleDownloadSvg() {
    if (!svg) return;
    const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.svg`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="card stack" style={{ padding: 18 }}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div className="row">
          <strong>{title}</strong>
          <span className="badge violet">
            {source === "loading" ? "Fetching diagram..." : source}
          </span>
        </div>
        <div className="row">
          <button type="button" className="btn btn-sm" onClick={handleCopy}>
            <Copy size={13} /> {copied ? "Copied" : "Copy Mermaid"}
          </button>
          {svg && (
            <button type="button" className="btn btn-sm" onClick={handleDownloadSvg}>
              <Download size={13} /> SVG
            </button>
          )}
        </div>
      </div>

      {svg ? (
        <div
          className="mermaid-svg-wrap"
          style={{
            overflowX: "auto",
            background: source === "local mermaid.js" && theme === "dark" ? "#0b192e" : "#ffffff",
            border: "1px solid var(--border-strong)",
            borderRadius: "var(--radius)",
            padding: 16,
            display: "flex",
            justifyContent: "center",
          }}
          dangerouslySetInnerHTML={{ __html: svg }}
        />
      ) : (
        <div className="stack">
          {source === "loading" ? (
            <div className="muted" style={{ padding: 24, textAlign: "center" }}>
              Rendering {title} via public API (Kroki.io / mermaid.ink)...
            </div>
          ) : (
            <>
              {error && <div className="muted">{error}</div>}
              <pre
                style={{
                  margin: 0,
                  padding: 12,
                  borderRadius: 8,
                  background: "var(--code-bg)",
                  border: "1px solid var(--border)",
                  overflowX: "auto",
                  fontSize: "0.78rem",
                }}
              >
                {code}
              </pre>
            </>
          )}
        </div>
      )}
    </div>
  );
}
