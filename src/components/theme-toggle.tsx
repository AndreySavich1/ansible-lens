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
      onClick={toggleTheme}
      className={cn(
        "relative flex size-7 items-center justify-center rounded-sm border border-border text-muted-foreground hover:text-foreground",
        className,
      )}
      aria-label={t("shell.toggleTheme")}
      title={next}
    >
      {theme === "dark" ? <Sun className="size-3.5" /> : <Moon className="size-3.5" />}
    </button>
  );
}
