import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { MarkdownView } from "@/components/markdown-view";
import { cn } from "@/lib/utils";

export function ReadmePanel({
  title,
  content,
  baseDir,
  className,
}: {
  title: string;
  content: string | null | undefined;
  baseDir: string;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  if (!content) return null;
  return (
    <section className={cn("rounded-[28px] bg-card p-3 shadow-soft", className)}>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center justify-between gap-3 rounded-2xl px-3 py-2 text-left hover:bg-accent"
      >
        <span className="text-[15px] font-semibold tracking-tight">{title}</span>
        <ChevronDown
          className={cn(
            "size-4 shrink-0 text-muted-foreground transition-transform",
            open && "rotate-180",
          )}
          strokeWidth={1.5}
        />
      </button>
      {open ? (
        <div className="px-3 pb-3 pt-2">
          <MarkdownView content={content} baseDir={baseDir} />
        </div>
      ) : null}
    </section>
  );
}
