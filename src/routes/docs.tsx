import { createFileRoute } from "@tanstack/react-router";
import { ExternalLink } from "lucide-react";
import { PageHeader } from "@/components/primitives";
import { useI18n } from "@/lib/i18n";

const DOCS = {
  en: {
    guide: "https://github.com/andreysavich1/ansible-lens/blob/main/docs/en/GUIDE.md",
    container: "https://github.com/andreysavich1/ansible-lens/blob/main/docs/en/CONTAINER_ENV.md",
  },
  ru: {
    guide: "https://github.com/andreysavich1/ansible-lens/blob/main/docs/ru/GUIDE.md",
    container: "https://github.com/andreysavich1/ansible-lens/blob/main/docs/ru/CONTAINER_ENV.md",
  },
} as const;

export const Route = createFileRoute("/docs")({
  head: () => ({
    meta: [{ title: "Documentation — Ansible Lens" }],
  }),
  component: DocsPage,
});

function DocsPage() {
  const { locale, t } = useI18n();
  const links = DOCS[locale];

  return (
    <>
      <PageHeader title={t("docs.title")} subtitle={t("docs.lead")} />
      <section className="rounded-[28px] bg-card p-6 shadow-soft">
        <a
          href={links.guide}
          target="_blank"
          rel="noreferrer"
          className="inline-flex h-11 items-center gap-2 rounded-2xl bg-primary px-5 text-sm font-medium text-primary-foreground shadow-float"
        >
          {t("docs.openGuide")}
          <ExternalLink className="size-4" strokeWidth={1.5} />
        </a>
        <a
          href={links.container}
          target="_blank"
          rel="noreferrer"
          className="mt-4 flex items-center gap-2 text-sm font-medium text-primary hover:underline"
        >
          {t("docs.container")}
          <ExternalLink className="size-3.5" strokeWidth={1.5} />
        </a>
      </section>
    </>
  );
}
