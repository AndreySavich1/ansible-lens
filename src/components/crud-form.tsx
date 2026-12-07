import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
  type InputHTMLAttributes,
  type KeyboardEvent,
  type ReactNode,
  type SelectHTMLAttributes,
} from "react";
import { Panel } from "@/components/primitives";
import { cn } from "@/lib/utils";
import { useT } from "@/lib/i18n";

export function FieldLabel({ children }: { children: ReactNode }) {
  return <label className="mb-1 block text-[11px] text-muted-foreground">{children}</label>;
}

export function FieldInput({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={cn(
        "mono h-8 w-full rounded-sm border border-border bg-background px-2 text-[12px] outline-none focus:border-primary/60",
        className,
      )}
    />
  );
}

export type SuggestOption = { value: string; hint?: string };

function asSuggestOptions(options: Array<string | SuggestOption>): SuggestOption[] {
  const seen = new Set<string>();
  const out: SuggestOption[] = [];
  for (const option of options) {
    const item = typeof option === "string" ? { value: option } : option;
    if (!item.value || seen.has(item.value)) continue;
    seen.add(item.value);
    out.push(item);
  }
  return out;
}

export type SuggestGroup = {
  id: string;
  label: string;
  options: Array<string | SuggestOption>;
};

function basename(value: string): string {
  const parts = value.split("/");
  return parts[parts.length - 1] ?? value;
}

function tightSubsequence(query: string, value: string): boolean {
  let index = 0;
  let start = -1;
  let end = -1;
  for (let cursor = 0; cursor < value.length && index < query.length; cursor += 1) {
    if (value[cursor] !== query[index]) continue;
    if (start < 0) start = cursor;
    end = cursor;
    index += 1;
  }
  if (index !== query.length || start < 0) return false;
  return end - start + 1 <= query.length + 2;
}

function editDistance(left: string, right: string): number {
  if (left === right) return 0;
  const prev = Array.from({ length: right.length + 1 }, (_, index) => index);
  const next = Array.from({ length: right.length + 1 }, () => 0);
  for (let i = 1; i <= left.length; i += 1) {
    next[0] = i;
    for (let j = 1; j <= right.length; j += 1) {
      const cost = left[i - 1] === right[j - 1] ? 0 : 1;
      next[j] = Math.min(next[j - 1]! + 1, prev[j]! + 1, prev[j - 1]! + cost);
    }
    for (let j = 0; j < prev.length; j += 1) prev[j] = next[j]!;
  }
  return prev[right.length] ?? left.length;
}

function scoreTight(value: string, query: string): number {
  if (!query) return 0;
  if (value === query) return 0;
  if (value.startsWith(query)) return 1;
  if (value.includes(query)) return 2;
  return -1;
}

function scoreLoose(value: string, query: string): number {
  const tight = scoreTight(value, query);
  if (tight >= 0) return tight;
  if (tightSubsequence(query, value)) return 3;
  if (query.length >= 3 && value.length <= 48) {
    const distance = editDistance(query, value);
    if (distance > 0 && distance <= 2 && distance / Math.max(value.length, query.length) <= 0.4)
      return 4;
  }
  return -1;
}

function scoreOption(option: SuggestOption, query: string): number {
  const value = option.value.toLowerCase();
  const hint = (option.hint ?? "").toLowerCase();
  const scores = [scoreTight(value, query), scoreLoose(basename(value), query)];
  const hintScore = scoreTight(hint, query);
  if (hintScore >= 0) scores.push(hintScore + 1);
  return Math.min(...scores.filter((score) => score >= 0), 99);
}

function rankSuggestMatches(
  options: SuggestOption[],
  query: string,
  limit: number,
  showAllWhenEmpty: boolean,
): SuggestOption[] {
  const q = query.trim().toLowerCase();
  if (!q) return showAllWhenEmpty ? options : options.slice(0, limit);
  return options
    .map((option) => ({ option, score: scoreOption(option, q) }))
    .filter((item) => item.score < 99)
    .sort((a, b) => a.score - b.score || a.option.value.localeCompare(b.option.value))
    .slice(0, limit)
    .map((item) => item.option);
}

export function SuggestInput({
  value,
  onChange,
  onPick,
  options,
  groups,
  filterText,
  placeholder,
  required,
  disabled,
  className,
  maxItems = 8,
  showAllWhenEmpty = false,
}: {
  value: string;
  onChange: (value: string) => void;
  onPick?: (value: string) => void;
  options?: Array<string | SuggestOption>;
  groups?: SuggestGroup[];
  filterText?: string;
  placeholder?: string;
  required?: boolean;
  disabled?: boolean;
  className?: string;
  maxItems?: number;
  showAllWhenEmpty?: boolean;
}) {
  const listId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const query = filterText ?? value;
  const sections = useMemo(() => {
    const source = groups?.length ? groups : [{ id: "all", label: "", options: options ?? [] }];
    const normalized = source.map((group) => ({
      id: group.id,
      label: group.label,
      options: asSuggestOptions(group.options),
    }));
    const typed = query.trim().toLowerCase();
    const completed =
      showAllWhenEmpty &&
      typed.length > 0 &&
      normalized.some((group) =>
        group.options.some((option) => option.value.toLowerCase() === typed),
      );
    const effectiveQuery = completed ? "" : query;
    return normalized
      .map((group) => ({
        id: group.id,
        label: group.label,
        matches: rankSuggestMatches(group.options, effectiveQuery, maxItems, showAllWhenEmpty),
      }))
      .filter((group) => group.matches.length > 0);
  }, [groups, options, query, maxItems, showAllWhenEmpty]);
  const matches = useMemo(() => sections.flatMap((group) => group.matches), [sections]);

  useEffect(() => {
    setActive(0);
  }, [query, open]);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  const pick = (next: string) => {
    onChange(next);
    onPick?.(next);
    setOpen(false);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (!open && (event.key === "ArrowDown" || event.key === "ArrowUp") && matches.length > 0) {
      event.preventDefault();
      setOpen(true);
      return;
    }
    if (!open) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((i) => Math.min(i + 1, matches.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (event.key === "Enter" && matches[active]) {
      event.preventDefault();
      pick(matches[active].value);
    } else if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false);
    }
  };

  return (
    <div ref={rootRef} className="relative">
      <input
        value={value}
        onChange={(e) => {
          onChange(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKeyDown}
        placeholder={placeholder}
        required={required}
        disabled={disabled}
        autoComplete="off"
        spellCheck={false}
        role="combobox"
        aria-expanded={open && matches.length > 0}
        aria-controls={listId}
        aria-autocomplete="list"
        className={cn(
          "mono h-8 w-full rounded-sm border border-border bg-background px-2 text-[12px] outline-none focus:border-primary/60",
          className,
        )}
      />
      {open && matches.length > 0 ? (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-30 mt-1 max-h-72 w-full overflow-auto rounded-sm border border-border bg-background py-1 shadow-md"
        >
          {sections.map((group) => (
            <li key={group.id}>
              {group.label ? (
                <div className="px-2 pb-0.5 pt-1.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
                  {group.label}
                </div>
              ) : null}
              <ul>
                {group.matches.map((item) => {
                  const index = matches.indexOf(item);
                  return (
                    <li key={item.value} role="option" aria-selected={index === active}>
                      <button
                        type="button"
                        className={cn(
                          "flex w-full min-w-0 items-center gap-2 px-2 py-1.5 text-left",
                          index === active ? "bg-surface-2" : "hover:bg-surface-2/70",
                        )}
                        onMouseDown={(e) => e.preventDefault()}
                        onMouseEnter={() => setActive(index)}
                        onClick={() => pick(item.value)}
                      >
                        <span className="mono min-w-0 truncate text-[12px]">{item.value}</span>
                        {item.hint ? (
                          <span className="ml-auto min-w-0 max-w-[50%] truncate text-[11px] text-muted-foreground">
                            {item.hint}
                          </span>
                        ) : null}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export function FieldSelect({
  className,
  children,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...props}
      className={cn(
        "mono h-8 w-full rounded-sm border border-border bg-background px-2 text-[12px] outline-none focus:border-primary/60",
        className,
      )}
    >
      {children}
    </select>
  );
}

export function FormActions({
  pending,
  onCancel,
  submitLabel,
}: {
  pending?: boolean;
  onCancel?: () => void;
  submitLabel?: string;
}) {
  const t = useT();
  return (
    <div className="mt-3 flex items-center gap-2">
      <button
        type="submit"
        disabled={pending}
        className="h-7 rounded-sm bg-primary px-3 text-[12px] font-medium text-primary-foreground disabled:opacity-60"
      >
        {pending ? t("common.saving") : (submitLabel ?? t("common.save"))}
      </button>
      {onCancel ? (
        <button
          type="button"
          onClick={onCancel}
          className="h-7 rounded-sm border border-border px-3 text-[12px] hover:border-border-strong"
        >
          {t("common.cancel")}
        </button>
      ) : null}
    </div>
  );
}

export function MutationStatus({
  isSuccess = false,
  isError = false,
  errorMessage = "",
}: {
  isSuccess?: boolean;
  isError?: boolean;
  errorMessage?: string;
}) {
  const t = useT();
  if (isSuccess) {
    return <span className="ml-2 text-[11px] text-success">{t("common.saved")}</span>;
  }
  if (isError) {
    return (
      <span className="ml-2 text-[11px] text-destructive">
        {errorMessage || t("common.failed")}
      </span>
    );
  }
  return null;
}

export function CrudPanel({
  title,
  children,
  className,
}: {
  title: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <Panel title={title} className={className ?? ""} bodyClassName="p-3">
      {children}
    </Panel>
  );
}

export function parseCommaList(value: string): string[] {
  return value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

export function parseJsonish(value: string): unknown {
  const trimmed = value.trim();
  if (!trimmed) return "";
  try {
    return JSON.parse(trimmed) as unknown;
  } catch {
    return value;
  }
}

export function errorDetail(err: unknown): string {
  if (err && typeof err === "object" && "body" in err) {
    const body = (err as { body?: { detail?: string }; message?: string }).body;
    if (body && typeof body === "object" && typeof body.detail === "string") return body.detail;
  }
  if (err instanceof Error) return err.message;
  return "";
}

export function useFormResetKey() {
  const [key, setKey] = useState(0);
  return { key, bump: () => setKey((k) => k + 1) };
}

export type FormSubmit = FormEvent<HTMLFormElement>;
export type InputChange = ChangeEvent<HTMLInputElement>;
export type SelectChange = ChangeEvent<HTMLSelectElement>;
