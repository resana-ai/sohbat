"use client";

import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { Button } from "@resana/ui/button";
import { Search, History } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState, useEffect } from "react";
import type { ScorecardPage } from "@/lib/published-kits";
import { formatter } from "@/lib/format";

function asciiDigits(text: string) {
  return text.replace(/[۰-۹٠-٩]/g, (digit) => String(digit.charCodeAt(0) & 15));
}

/** Search the entire tenant catalog. Only a deliberate selection can create a round. */
export function KitSelector({ initial }: { initial: ScorecardPage }) {
  const t = useTranslations("kitSelection");
  const locale = useLocale();
  const f = formatter(locale);
  const [q, setQ] = useState("");
  const [version, setVersion] = useState("");
  const [status, setStatus] = useState("published");
  const [trail, setTrail] = useState([""]);
  const [chosen, setChosen] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [response, setResponse] = useState<{ key: string; page: ScorecardPage | null }>({ key: "0", page: initial });
  const query = new URLSearchParams({
    q: q.trim(),
    version: asciiDigits(version),
    status,
    cursor: trail.at(-1) ?? "",
  }).toString();
  const key = attempt === 0 ? "0" : attempt + "-" + query;
  const loading = response.key !== key;
  const page = loading ? null : response.page;
  const selected = page?.items.find((item) => item.id === chosen && item.status === "published");
  function search(next = [""]) {
    setChosen("");
    setTrail(next);
    setAttempt((n) => n + 1);
  }
  useEffect(() => {
    if (key === "0") return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const result = await fetch("/api/kit-versions?" + query, { signal: controller.signal, cache: "no-store" });
        if (!result.ok) throw new Error();
        const payload = (await result.json()) as ScorecardPage;
        if (!controller.signal.aborted) setResponse({ key, page: payload });
      } catch {
        if (!controller.signal.aborted) setResponse({ key, page: null });
      }
    }, 220);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [key, query]);
  const retired = status === "retired";
  return (
    <fieldset className="grid min-w-0 gap-3 border-b border-line pb-4" aria-busy={loading}>
      <legend className="pb-2 text-sm font-semibold">{t("title")}</legend>
      <div className="grid grid-cols-[minmax(0,1fr)_6rem] gap-2">
        <Field label={t("search")}>
          <Input
            type="search"
            value={q}
            maxLength={100}
            onChange={(e) => {
              setQ(e.target.value);
              search();
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") e.preventDefault();
            }}
          />
        </Field>
        <Field label={t("version")}>
          <Input
            inputMode="numeric"
            maxLength={9}
            placeholder={t("any")}
            value={version}
            onChange={(e) => {
              if (/^([1-9]\d*)?$/.test(asciiDigits(e.target.value))) {
                setVersion(e.target.value);
                search();
              }
            }}
          />
        </Field>
      </div>
      <div className="flex flex-wrap gap-2">
        {(["published", "retired"] as const).map((value) => (
          <Button
            key={value}
            variant={status === value ? "primary" : "outline"}
            type="button"
            size="sm"
            aria-pressed={value === status}
            onClick={() => {
              setStatus(value);
              search();
            }}
          >
            {value === "published" ? <Search size={14} aria-hidden /> : <History size={14} aria-hidden />}
            {t(value)}
          </Button>
        ))}
      </div>
      <p className="text-sm text-muted" role="status">
        {loading
          ? t("loading")
          : !page
            ? t("failed")
            : !page.total
              ? t("empty")
              : t("count", { count: f.number(page.total), page: f.number(trail.length) })}
      </p>
      {!loading && !page && (
        <Button type="button" variant="outline" size="sm" onClick={() => search(trail)}>
          {t("retry")}
        </Button>
      )}
      <Field label={t("choose")} required>
        <NativeSelect
          required
          name="kit_version_id"
          value={selected?.id ?? ""}
          onChange={(e) => setChosen(e.target.value)}
        >
          <option disabled value="">
            {t(retired ? "readOnly" : "choose")}
          </option>
          {page?.items.map((item) => (
            <option key={item.id} disabled={item.status !== "published"} value={item.id}>
              {item.title} · {locale === "en" ? item.role_en : item.role_fa} · {t("version")} {f.digits(item.version)}
            </option>
          ))}
        </NativeSelect>
      </Field>
      {selected && (
        <>
          <input type="hidden" name="kit_id" value={selected.kit_id} />
          <p className="text-sm leading-6">
            {selected.title} · {t("version")} {f.digits(selected.version)} ·{" "}
            {t("minutes", { value: f.digits(selected.duration_min) })} · {f.date(selected.published_at)}
          </p>
        </>
      )}
      {retired && (
        <>
          <p className="text-sm text-muted">{t("history")}</p>
          <ul className="divide-y divide-line">
            {page?.items.map((item) => (
              <li key={item.id} className="py-2 text-sm">
                {item.title} · {t("version")} {f.digits(item.version)} · {f.date(item.published_at)}
              </li>
            ))}
          </ul>
        </>
      )}
      <div className="flex flex-wrap gap-2">
        {trail.length > 1 && (
          <Button type="button" variant="outline" size="sm" onClick={() => search(trail.slice(0, -1))}>
            {t("previous")}
          </Button>
        )}
        {page?.next_cursor && (
          <Button type="button" variant="outline" size="sm" onClick={() => search([...trail, page.next_cursor!])}>
            {t("next")}
          </Button>
        )}
      </div>
    </fieldset>
  );
}
