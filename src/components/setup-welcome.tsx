import { Link } from "@tanstack/react-router";
import { FolderGit2 } from "lucide-react";
import { Panel } from "@/components/primitives";
import { useT } from "@/lib/i18n";

export function SetupWelcome() {
  const t = useT();

  return (
    <Panel title={t("setup.title")} className="mt-3">
      <p className="text-[13px] leading-relaxed text-muted-foreground">{t("setup.lead")}</p>
      <ul className="mt-3 list-inside list-disc space-y-1 text-[12.5px] text-muted-foreground">
        <li>{t("setup.step1")}</li>
        <li>{t("setup.step2")}</li>
        <li>{t("setup.step3")}</li>
      </ul>
      <Link
        to="/settings"
        className="mt-4 inline-flex h-8 items-center gap-2 rounded-sm bg-primary px-3 text-[12.5px] font-medium text-primary-foreground hover:bg-primary/90"
      >
        <FolderGit2 className="size-3.5" />
        {t("setup.cta")}
      </Link>
    </Panel>
  );
}
