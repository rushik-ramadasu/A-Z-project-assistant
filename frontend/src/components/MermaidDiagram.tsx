import { useEffect, useId, useState } from "react";
import mermaid from "mermaid";
import { Copy, Download } from "lucide-react";

interface MermaidDiagramProps {
  title: string;
  code: string;
  theme: "dark" | "light";
}

export function MermaidDiagram({ title, code, theme }: MermaidDiagramProps) {
  const rawId = useId();
  const safeId = `mmd-${rawId.replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [svg, setSvg] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let cancelled = false;
    mermaid.initialize({
      startOnLoad: false,
      theme: theme === "dark" ? "dark" : "default",
      securityLevel: "strict",
      fontFamily: '"Geist", system-ui, sans-serif',
    });

    mermaid
      .render(`${safeId}-${Date.now()}`, code)
      .then((res) => {
        if (!cancelled) {
          setSvg(res.svg);
          setError(null);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setSvg("");
          setError("Could not render diagram preview; raw Mermaid code shown below.");
        }
      });

    return () => {
      cancelled = true;
    };
  }, [code, theme, safeId]);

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
        <strong>{title}</strong>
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
          style={{
            overflowX: "auto",
            background: "var(--bg-elevated)",
            border: "1px solid var(--border)",
            borderRadius: 10,
            padding: 16,
            display: "flex",
            justifyContent: "center",
          }}
          dangerouslySetInnerHTML={{ __html: svg }}
        />
      ) : (
        <div className="stack">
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
        </div>
      )}
    </div>
  );
}
