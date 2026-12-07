import { useEffect, useId, useState, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Link } from "@tanstack/react-router";
import { apiGetBlob } from "@/lib/api/client";
import { useTheme } from "@/lib/theme";

function resolveRepoPath(baseDir: string, href: string): string | null {
  if (!href || href.startsWith("#") || /^(https?:|mailto:|data:)/i.test(href)) return null;
  const clean = href.split("#")[0]?.split("?")[0] ?? "";
  if (!clean) return null;
  const parts = [...(baseDir ? baseDir.split("/") : []), ...clean.split("/")];
  const stack: string[] = [];
  for (const part of parts) {
    if (!part || part === ".") continue;
    if (part === "..") {
      if (!stack.length) return null;
      stack.pop();
      continue;
    }
    stack.push(part);
  }
  return stack.join("/");
}

function RepoImage({
  src,
  alt,
  baseDir,
}: {
  src: string | undefined;
  alt: string | undefined;
  baseDir: string;
}) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!src) return;
    if (/^(https?:|data:)/i.test(src)) {
      setUrl(src);
      return;
    }
    const path = resolveRepoPath(baseDir, src);
    if (!path) return;
    let cancelled = false;
    let objectUrl = "";
    apiGetBlob(`/api/repository/raw?path=${encodeURIComponent(path)}`)
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => {
        if (!cancelled) setUrl(null);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [src, baseDir]);
  if (!url) return null;
  return <img src={url} alt={alt ?? ""} />;
}

function MermaidBlock({ code, theme }: { code: string; theme: "dark" | "light" }) {
  const reactId = useId().replace(/:/g, "");
  const [svg, setSvg] = useState("");
  useEffect(() => {
    let cancelled = false;
    void import("mermaid").then(async ({ default: mermaid }) => {
      mermaid.initialize({
        startOnLoad: false,
        securityLevel: "strict",
        theme: theme === "dark" ? "dark" : "neutral",
      });
      try {
        const renderId = `mmd-${reactId}-${theme}`;
        const rendered = await mermaid.render(renderId, code);
        // Mermaid removes the temporary node by id after render. Keep a copy with a different id.
        const html = rendered.svg.replaceAll(renderId, `${renderId}-view`);
        if (!cancelled) setSvg(html);
      } catch {
        if (!cancelled) setSvg("");
      }
    });
    return () => {
      cancelled = true;
    };
  }, [code, reactId, theme]);
  if (!svg) {
    return (
      <pre>
        <code>{code}</code>
      </pre>
    );
  }
  return (
    <div className="readme-diagram overflow-x-auto" dangerouslySetInnerHTML={{ __html: svg }} />
  );
}

function mermaidSource(node: ReactNode): string | null {
  if (!node || typeof node !== "object" || !("props" in node)) return null;
  const props = (node as { props?: { className?: string; children?: ReactNode } }).props;
  const className = props?.className ?? "";
  if (!className.includes("language-mermaid")) return null;
  return String(props?.children ?? "").replace(/\n$/, "");
}

export function MarkdownView({ content, baseDir }: { content: string; baseDir: string }) {
  const { theme } = useTheme();
  return (
    <div className="readme">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => {
            const resolved = href ? resolveRepoPath(baseDir, href) : null;
            if (resolved) {
              return (
                <Link to="/repository" search={{ file: resolved, line: 0 }}>
                  {children}
                </Link>
              );
            }
            if (href && /^(https?:|mailto:)/i.test(href)) {
              return (
                <a href={href} target="_blank" rel="noreferrer">
                  {children}
                </a>
              );
            }
            return <span>{children}</span>;
          },
          img: ({ src, alt }) => <RepoImage src={src} alt={alt} baseDir={baseDir} />,
          pre: ({ children }) => {
            const source = mermaidSource(Array.isArray(children) ? children[0] : children);
            if (source !== null) return <MermaidBlock code={source} theme={theme} />;
            return <pre>{children}</pre>;
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
