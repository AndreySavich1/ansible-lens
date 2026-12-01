import { Moon, Sun } from "lucide-react";
import { useT } from "@/lib/i18n";
import { useTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

export function ThemeToggle({ className }: { className?: string }) {
  const { theme, toggleTheme } = useTheme();
  const t = useT();
  const next = theme === "dark" ? t("common.themeLight") : t("common.themeDark");

  return (
    <button
      type="button"
      onClick={(event) => {
        const rect = event.currentTarget.getBoundingClientRect();
        toggleTheme({ x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 });
      }}
      className={cn(
        "grid size-11 place-items-center rounded-2xl border border-border/70 bg-card/60 text-muted-foreground transition-colors hover:text-primary",
        className,
      )}
      aria-label={t("shell.toggleTheme")}
      title={next}
    >
      {theme === "dark" ? (
        <Sun className="size-4" strokeWidth={1.5} />
      ) : (
        <Moon className="size-4" strokeWidth={1.5} />
      )}
    </button>
  );
}
