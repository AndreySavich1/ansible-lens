import { createFileRoute, Link } from "@tanstack/react-router";
import { useMemo, useState, type FormEvent } from "react";
import { Chip, PageHeader, Panel } from "@/components/primitives";
import { VariableTracePanel } from "@/components/variable-trace-panel";
import { useAppState } from "@/lib/app-state";
import {
  useGroups,
  useHosts,
  useUpsertVariable,
  useVariableTrace,
  useVariables,
} from "@/lib/api/hooks";
import { suggestBranch, usePendingChanges } from "@/lib/pending-changes";
import { cn } from "@/lib/utils";
import { useT } from "@/lib/i18n";
import {
  CrudPanel,
  FieldInput,
  FieldLabel,
  FieldSelect,
  FormActions,
  MutationStatus,
  SuggestInput,
  errorDetail,
  parseJsonish,
  type InputChange,
  type SelectChange,
} from "@/components/crud-form";

export const Route = createFileRoute("/variables")({
  validateSearch: (search: Record<string, unknown>) => ({
    name: typeof search["name"] === "string" ? search["name"] : "",
    host: typeof search["host"] === "string" ? search["host"] : "",
  }),
  head: () => ({
    meta: [{ title: "Variables — Ansible Lens" }],
  }),
  component: VariablesPage,
});

function VariablesPage() {
  const { project } = useAppState();
  const t = useT();
  const navigate = Route.useNavigate();
  const { name, host } = Route.useSearch();
  const { data: variables = [], isLoading, error } = useVariables(project);
  const { data: hosts = [] } = useHosts(project);
  const { data: groups = [] } = useGroups(project);
  const upsert = useUpsertVariable(project);
  const { offer } = usePendingChanges();

  const [query, setQuery] = useState("");
  const [varName, setVarName] = useState("");
  const [varValue, setVarValue] = useState("");
  const [scope, setScope] = useState("group");
  const [scopeRef, setScopeRef] = useState("all");

  const selectedHost = host || hosts[0]?.name || "";

  const hostVars = useMemo(
    () =>
      variables.flatMap((v) => {
        const hit = v.hosts.find((h) => h.host === selectedHost);
        if (!hit) return [];
        return [
          {
            name: v.name,
            effective: hit.effectiveValue,
            is_secret: v.is_secret,
            scope: hit.scope,
            file: hit.file,
          },
        ];
      }),
    [variables, selectedHost],
  );

  const selectedName = hostVars.some((v) => v.name === name) ? name : hostVars[0]?.name || "";

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return hostVars;
    return hostVars.filter((v) => {
      if (v.name.toLowerCase().includes(q)) return true;
      if (v.scope?.toLowerCase().includes(q)) return true;
      if (shownValue(v.is_secret, v.effective).toLowerCase().includes(q)) return true;
      return false;
    });
  }, [hostVars, query]);

  const nameOptions = useMemo(
    () =>
      hostVars.map((v) => ({
        value: v.name,
        hint: shownValue(v.is_secret, v.effective),
      })),
    [hostVars],
  );

  const scopeRefOptions = useMemo(() => {
    if (scope === "host") return hosts.map((h) => h.name);
    const names = groups.map((g) => g.name);
    if (!names.includes("all")) names.unshift("all");
    return names;
  }, [scope, hosts, groups]);

  const { data: trace, isLoading: traceLoading } = useVariableTrace(
    project,
    selectedHost,
    selectedName,
  );

  const select = (nextName: string, nextHost?: string) => {
    void navigate({
      search: {
        name: nextName,
        host: nextHost || selectedHost,
      },
    });
  };

  const selectHost = (nextHost: string) => {
    const stillThere = variables.some(
      (v) => v.name === selectedName && v.hosts.some((h) => h.host === nextHost),
    );
    const fallback =
      variables.find((v) => v.hosts.some((h) => h.host === nextHost))?.name ?? selectedName;
    select(stillThere ? selectedName : fallback, nextHost);
  };

  const fromRole =
    (varName === "" || varName === selectedName) &&
    trace?.chain.find((layer) => layer.effective)?.scope === "role-default";

  const onSaveVar = (e: FormEvent) => {
    e.preventDefault();
    const savedName = varName.trim();
    upsert.mutate(
      {
        name: savedName,
        value: parseJsonish(varValue),
        scope,
        scope_ref: scopeRef.trim(),
      },
      {
        onSuccess: (result) => {
          const token = result.result["change_token"];
          const file = result.result["file"];
          if (typeof token === "string") {
            offer({
              token,
              project,
              name: savedName,
              file: typeof file === "string" ? file : "",
              branch: suggestBranch(savedName, token),
              comment: t("variables.mrCommentDefault", { name: savedName }),
            });
          }
          setVarName("");
          setVarValue("");
        },
      },
    );
  };

  const fillFromVariable = (nextName: string, nextHost?: string) => {
    const match = variables.find((v) => v.name === nextName);
    setVarName(nextName);
    if (!match) return;
    if (!match.is_secret) {
      const layerValue = match.hosts.find((h) => h.host === (nextHost || selectedHost));
      setVarValue(formatValue(layerValue?.effectiveValue ?? match.sample_effective));
    }
    const layer = match.hosts.find((h) => h.host === (nextHost || selectedHost)) ?? match.hosts[0];
    const target = inferWriteTarget(layer?.file ?? null, layer?.host ?? nextHost);
    if (target) {
      setScope(target.scope);
      setScopeRef(target.scopeRef);
    }
  };

  const onQuery = (e: InputChange) => setQuery(e.target.value);
  const onVarValue = (e: InputChange) => setVarValue(e.target.value);
  const onScope = (e: SelectChange) => {
    const next = e.target.value;
    setScope(next);
    if (next === "all") setScopeRef("all");
    else if (next === "host") setScopeRef(selectedHost || hosts[0]?.name || "");
    else if (scopeRef === "all" || hosts.some((h) => h.name === scopeRef)) {
      setScopeRef(groups[0]?.name && groups[0].name !== "all" ? groups[0].name : "all");
    }
  };

  return (
    <>
      <PageHeader
        title={t("variables.title")}
        subtitle={t("variables.subtitle")}
        meta={
          <>
            <Chip tone="primary">{project}</Chip>
            {selectedName ? <Chip tone="muted">{selectedName}</Chip> : null}
            {selectedHost ? <Chip tone="muted">{selectedHost}</Chip> : null}
          </>
        }
      />

      <CrudPanel title={t("variables.addTitle")} className="mb-3">
        {!project ? (
          <p className="text-[12px] text-muted-foreground">{t("crud.needProject")}</p>
        ) : (
          <form onSubmit={onSaveVar} className="grid gap-3 md:grid-cols-4">
            <div>
              <FieldLabel>{t("variables.name")}</FieldLabel>
              <SuggestInput
                value={varName}
                onChange={setVarName}
                onPick={(next) => {
                  fillFromVariable(next, selectedHost);
                  select(next, selectedHost);
                }}
                options={nameOptions}
                required
              />
            </div>
            <div>
              <FieldLabel>{t("variables.value")}</FieldLabel>
              <FieldInput value={varValue} onChange={onVarValue} required />
            </div>
            <div>
              <FieldLabel>{t("variables.scope")}</FieldLabel>
              <FieldSelect value={scope} onChange={onScope}>
                <option value="host">host</option>
                <option value="group">group</option>
                <option value="all">all</option>
              </FieldSelect>
            </div>
            <div>
              <FieldLabel>{t("variables.scopeRef")}</FieldLabel>
              <SuggestInput
                value={scopeRef}
                onChange={setScopeRef}
                options={scopeRefOptions}
                required
              />
            </div>
            {fromRole ? (
              <p className="md:col-span-4 text-[12px] text-muted-foreground">
                {t("variables.roleReadOnly")}
              </p>
            ) : null}
            <div className="md:col-span-4">
              <FormActions
                pending={upsert.isPending}
                submitLabel={fromRole ? t("variables.overrideInfra") : t("common.save")}
              />
              <MutationStatus
                isSuccess={upsert.isSuccess}
                isError={upsert.isError}
                errorMessage={errorDetail(upsert.error)}
              />
            </div>
          </form>
        )}
      </CrudPanel>

      {isLoading ? (
        <div className="text-[12px] text-muted-foreground">{t("variables.loading")}</div>
      ) : error ? (
        <div className="text-[12px] text-destructive">{t("common.failedLoad")}</div>
      ) : (
        <div className="grid min-w-0 gap-3 lg:grid-cols-[minmax(0,320px)_minmax(0,1fr)]">
          <Panel
            title={t("variables.list")}
            action={
              hostVars.length > 0 ? (
                <span className="mono text-[11px] text-muted-foreground">
                  {filtered.length}/{hostVars.length}
                </span>
              ) : null
            }
            bodyClassName="p-0 max-h-[70vh] overflow-auto"
          >
            <div className="space-y-2 border-b border-border/60 p-2">
              <FieldSelect
                value={selectedHost}
                onChange={(e) => selectHost(e.target.value)}
                aria-label={t("variables.hostContext")}
              >
                {hosts.length === 0 ? <option value="">{t("variables.hostContext")}</option> : null}
                {hosts.map((h) => (
                  <option key={h.name} value={h.name}>
                    {h.name}
                  </option>
                ))}
              </FieldSelect>
              <div className="flex flex-wrap gap-1">
                {hosts.map((h) => (
                  <button key={h.name} type="button" onClick={() => selectHost(h.name)}>
                    <Chip tone={h.name === selectedHost ? "primary" : "muted"}>{h.name}</Chip>
                  </button>
                ))}
              </div>
              <FieldInput
                value={query}
                onChange={onQuery}
                placeholder={t("variables.search")}
                autoComplete="off"
                spellCheck={false}
              />
            </div>
            {filtered.map((v) => (
              <button
                key={v.name}
                type="button"
                onClick={() => {
                  select(v.name, selectedHost);
                  fillFromVariable(v.name, selectedHost);
                }}
                className={cn(
                  "flex w-full min-w-0 items-center gap-2 border-b border-border/60 px-3 py-2 text-left last:border-0 hover:bg-surface-2/60",
                  selectedName === v.name && "bg-surface-2",
                )}
              >
                <div className="min-w-0 flex-1 overflow-hidden">
                  <div className="mono truncate text-[12px]">{v.name}</div>
                  <div className="text-[11px] text-muted-foreground">{v.scope ?? "—"}</div>
                </div>
                <span className="mono max-w-[40%] shrink-0 truncate text-[11.5px] text-muted-foreground">
                  {shownValue(v.is_secret, v.effective)}
                </span>
              </button>
            ))}
            {variables.length === 0 ? (
              <div className="px-3 py-2 text-[12px] text-muted-foreground">
                {t("variables.empty")}
              </div>
            ) : hostVars.length === 0 ? (
              <div className="px-3 py-2 text-[12px] text-muted-foreground">
                {t("variables.emptyHost")}
              </div>
            ) : filtered.length === 0 ? (
              <div className="px-3 py-2 text-[12px] text-muted-foreground">
                {t("variables.noMatch")}
              </div>
            ) : null}
          </Panel>

          <div className="min-w-0 overflow-hidden">
            <Panel
              title={
                <span className="mono normal-case tracking-normal">
                  {selectedName || "—"} @ {selectedHost || "—"}
                </span>
              }
            >
              {traceLoading ? (
                <div className="text-[12px] text-muted-foreground">{t("common.loading")}</div>
              ) : !trace || trace.chain.length === 0 ? (
                <div className="text-[12px] text-muted-foreground">—</div>
              ) : (
                <>
                  <p className="mb-3 text-[12px] leading-5 text-muted-foreground">
                    {t("variables.precedenceHint")}
                  </p>
                  <VariableTracePanel trace={trace} />
                  <div className="mt-3 text-[12px]">
                    <Link
                      to="/hosts/$host"
                      params={{ host: selectedHost }}
                      className="text-primary"
                    >
                      {t("variables.openHost")}: {selectedHost} →
                    </Link>
                  </div>
                </>
              )}
            </Panel>
          </div>
        </div>
      )}
    </>
  );
}

function inferWriteTarget(
  file: string | null,
  host?: string,
): { scope: string; scopeRef: string } | null {
  if (!file) return null;
  const hostVars = file.match(/host_vars\/([^/]+)\.ya?ml$/);
  if (hostVars?.[1]) return { scope: "host", scopeRef: hostVars[1] };
  if (/group_vars\/all\.ya?ml$/.test(file)) return { scope: "all", scopeRef: "all" };
  const groupVars = file.match(/group_vars\/([^/]+)\//);
  if (groupVars?.[1]) return { scope: "group", scopeRef: groupVars[1] };
  if (host) return { scope: "group", scopeRef: "all" };
  return null;
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string") return value.length === 0 ? '""' : value;
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

function shownValue(isSecret: boolean, value: unknown): string {
  const text = formatValue(value);
  if (!isSecret) return text;
  if (
    !text ||
    text === "[ SECRET ]" ||
    text.includes("$ANSIBLE_VAULT") ||
    text.trim().startsWith("!vault")
  ) {
    return "[ SECRET ]";
  }
  return text;
}
