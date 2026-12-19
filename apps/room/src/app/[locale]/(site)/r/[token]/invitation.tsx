"use client";

import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { ConfirmDialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { InlineLoading } from "@resana/ui/loading";
import { OtpInput } from "@resana/ui/otp-input";
import { Bot, CircleHelp, Clock, EyeOff, ListChecks, Send, ShieldCheck, Undo2, UserRound } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";
import { asProblem, ProblemView } from "@/components/problem-view";
import { useRouter } from "@/i18n/navigation";
import { call, clearInvitation, type Problem, savePrefs } from "@/lib/api";
import { formatter } from "@/lib/format";
import { FINISHED, type RoomView } from "@/lib/room-types";

type Load = { state: "loading" } | { state: "error"; problem: Problem } | { state: "ready"; view: RoomView };

/** The invitation page: who asks, what is and is not looked at, the AI disclosure, and the choices. */
export function Invitation({ token }: { token: string }) {
  return <InvitationView key={token} token={token} />;
}

function InvitationView({ token }: { token: string }) {
  const t = useTranslations("invite");
  const locale = useLocale() as "fa" | "en";
  const router = useRouter();
  const [load, setLoad] = useState<Load>({ state: "loading" });

  const open = useCallback(async () => {
    setLoad({ state: "loading" });
    try {
      setLoad({ state: "ready", view: await call<RoomView>(`/room/${token}`) });
    } catch (error) {
      setLoad({ state: "error", problem: asProblem(error) });
    }
  }, [token]);

  useEffect(() => {
    void Promise.resolve().then(open);
  }, [open]);

  if (load.state === "loading") return <InlineLoading label={t("loading")} />;
  if (load.state === "error") return <ProblemView problem={load.problem} onRetry={() => void open()} />;
  const view = load.view;
  if (view.status === "withdrawn") return <Alert tone="info">{t("problem_invitation-revoked")}</Alert>;
  if (view.requires_claim)
    return <Claim token={token} view={view} onClaimed={(next) => router.replace(`/r/${next}`)} />;
  if (FINISHED.includes(view.status)) {
    return (
      <div className="mx-auto flex max-w-xl flex-col gap-4 pt-6">
        <Alert tone="success" title={t("doneTitle")}>
          {t("doneBody")}
        </Alert>
        <Button className="self-start" onClick={() => router.push(`/r/${token}/done`)}>
          <ListChecks aria-hidden /> {t("doneCta")}
        </Button>
      </div>
    );
  }
  return <Form token={token} view={view} locale={locale} />;
}

function Form({ token, view, locale }: { token: string; view: RoomView; locale: "fa" | "en" }) {
  const t = useTranslations("invite");
  const f = formatter(locale);
  const router = useRouter();
  const practice = view.kind === "practice";
  const confirmed = view.consents.disclosure_confirmed;
  const [saved, setSaved] = useState(confirmed);
  const [ai, setAi] = useState(confirmed);
  const [recording, setRecording] = useState(view.consents.recording);
  const [accom, setAccom] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Problem | null>(null);
  const [withdrawing, setWithdrawing] = useState(false);
  const [withdrawn, setWithdrawn] = useState(false);

  const toggle = (name: string, on: boolean) =>
    setAccom((all) => (on ? [...new Set([...all, name])] : all.filter((x) => x !== name)));

  async function go() {
    if (busy || !ai) return;
    setBusy(true);
    setError(null);
    try {
      if (!saved) {
        await call(`/room/${token}/consents`, { method: "POST", json: { ai_disclosure: true, recording } });
        setSaved(true);
      }
      if (!confirmed) {
        // A retry or reload must not change a text-only interview to voice.
        savePrefs(token, { textMode: accom.includes("text_mode"), accommodations: accom });
        if (accom.length) await call(`/room/${token}/accommodations`, { method: "POST", json: { types: accom } });
      }
      router.push(`/r/${token}/check`);
    } catch (e) {
      setError(asProblem(e));
      setBusy(false);
    }
  }

  async function withdraw() {
    setBusy(true);
    setError(null);
    try {
      await call(`/room/${token}/withdraw`, { method: "POST" });
      clearInvitation(token);
      setWithdrawn(true);
      setWithdrawing(false);
    } catch (e) {
      setError(asProblem(e));
    } finally {
      setBusy(false);
    }
  }

  if (withdrawn) {
    return (
      <div className="mx-auto max-w-xl pt-6">
        <Alert tone="success">{t("withdrawn")}</Alert>
      </div>
    );
  }
  if (view.paused) {
    return (
      <div className="mx-auto max-w-xl pt-6">
        <Alert tone="info" title={t("pausedTitle")}>
          {t("pausedBody")}
          {view.alt_path.contact ? (
            <span className="mt-1 block">{t("altContactIs", { contact: view.alt_path.contact })}</span>
          ) : null}
        </Alert>
      </div>
    );
  }
  const kicker = view.preview ? t("previewKicker") : practice ? t("practiceKicker") : t("kicker");
  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <header className="flex flex-col gap-2">
        <p className="text-sm font-semibold text-product-fg">{kicker}</p>
        <h1 className="text-2xl font-bold sm:text-3xl">{view.title}</h1>
        {view.company ? <p className="text-muted">{t("from", { company: view.company })}</p> : null}
        <ul className="mt-1 flex flex-wrap gap-2">
          <li>
            <Badge tone="neutral">
              <Clock aria-hidden /> {t("duration", { min: f.digits(view.duration_min) })}
            </Badge>
          </li>
          <li>
            <Badge tone="neutral">
              <ListChecks aria-hidden /> {t("questions", { n: f.digits(view.questions) })}
            </Badge>
          </li>
          <li>
            <Badge tone="neutral">{view.language === "en" ? t("langEn") : t("langFa")}</Badge>
          </li>
          {view.deadline ? (
            <li>
              <Badge tone="warning">{t("deadline", { date: f.date(view.deadline) })}</Badge>
            </li>
          ) : null}
        </ul>
        {view.preview ? <Alert tone="info">{t("previewNote")}</Alert> : null}
        {practice && !view.preview ? <Alert tone="info">{t("practiceNote")}</Alert> : null}
      </header>

      <Card tone="flow" data-testid="disclosure">
        <CardContent className="flex flex-col gap-3 p-5">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <Bot aria-hidden className="size-5 text-ai-fg" /> {t("disclosureTitle")}
          </h2>
          <p className="whitespace-pre-line leading-8">{view.disclosure[locale]}</p>
        </CardContent>
      </Card>

      <section className="grid gap-4 sm:grid-cols-2" aria-label={t("measuredTitle")}>
        <Card>
          <CardContent className="flex flex-col gap-2 p-5">
            <h2 className="flex items-center gap-2 text-base font-bold">
              <ShieldCheck aria-hidden className="size-5 text-success-fg" /> {t("measuredTitle")}
            </h2>
            <p className="text-sm text-muted">{t("measuredBody")}</p>
            <ul className="list-disc ps-5 text-sm">
              {view.competencies.map((name) => (
                <li key={name}>{name}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex flex-col gap-2 p-5">
            <h2 className="flex items-center gap-2 text-base font-bold">
              <EyeOff aria-hidden className="size-5 text-danger-fg" /> {t("notMeasuredTitle")}
            </h2>
            <ul className="list-disc ps-5 text-sm">
              <li>{t("notFace")}</li>
              <li>{t("notTone")}</li>
              <li>{t("notDecision")}</li>
            </ul>
          </CardContent>
        </Card>
      </section>

      {confirmed ? (
        <Alert tone="success" title={t("resume")}>
          {t("resumeNote")}
        </Alert>
      ) : (
        <>
          <Card>
            <CardContent className="flex flex-col gap-4 p-5">
              <h2 className="text-base font-bold">{t("consentTitle")}</h2>
              <CheckboxField
                label={t("consentAi")}
                description={t("consentAiHint")}
                checked={ai}
                disabled={saved || busy}
                onCheckedChange={(v) => setAi(v === true)}
                data-testid="consent-ai"
              />
              <CheckboxField
                label={practice ? t("consentRecordingPractice") : t("consentRecording")}
                description={
                  practice
                    ? t("consentRecordingPracticeHint")
                    : t("consentRecordingHint", { days: f.digits(view.recording.retention_days) })
                }
                checked={recording}
                disabled={saved || busy}
                onCheckedChange={(v) => setRecording(v === true)}
                data-testid="consent-recording"
              />
            </CardContent>
          </Card>
          <Card>
            <CardContent className="flex flex-col gap-4 p-5">
              <div>
                <h2 className="text-base font-bold">{t("accomTitle")}</h2>
                <p className="mt-1 text-sm text-muted">{t("accomHint")}</p>
              </div>
              {view.accommodations.map((name) => (
                <CheckboxField
                  key={name}
                  label={t(`accom_${name}` as never)}
                  checked={accom.includes(name)}
                  disabled={busy}
                  onCheckedChange={(v) => toggle(name, v === true)}
                />
              ))}
            </CardContent>
          </Card>
        </>
      )}

      {error && !withdrawing ? (
        <Alert tone="danger" title={t("problem_other")}>
          {error.title}
        </Alert>
      ) : null}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <Button size="lg" disabled={!ai} loading={busy} onClick={() => void go()} data-testid="continue">
          {confirmed ? t("resume") : t("continue")}
        </Button>
        {!practice || !view.preview ? (
          <ConfirmDialog
            open={withdrawing}
            onOpenChange={(open) => {
              if (!busy) {
                if (open) setError(null);
                setWithdrawing(open);
              }
            }}
            trigger={
              <Button variant="ghost" size="sm" className="text-muted" disabled={busy}>
                <Undo2 aria-hidden /> {t("withdraw")}
              </Button>
            }
            title={t("withdraw")}
            description={t("withdrawAsk")}
            confirmLabel={t("withdrawYes")}
            cancelLabel={t("withdrawNo")}
            tone="danger"
            loading={busy}
            onConfirm={withdraw}
          >
            {error ? <Alert tone="danger">{error.title}</Alert> : null}
          </ConfirmDialog>
        ) : null}
      </div>

      {view.alt_path.available ? <AltPath token={token} contact={view.alt_path.contact} /> : null}
    </div>
  );
}

function AltPath({ token, contact }: { token: string; contact: string | null }) {
  const t = useTranslations("invite");
  const [open, setOpen] = useState(false);
  const [preferred, setPreferred] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null | undefined>(undefined);
  const [error, setError] = useState<Problem | null>(null);

  async function send() {
    setBusy(true);
    setError(null);
    try {
      const res = await call<{ contact: string | null }>(`/room/${token}/alternative-request`, {
        method: "POST",
        json: { preferred_contact: preferred || null, note: note || null },
      });
      setDone(res.contact ?? contact);
    } catch (e) {
      setError(asProblem(e));
    } finally {
      setBusy(false);
    }
  }

  if (done !== undefined) {
    return (
      <Alert tone="success" title={t("altDone")}>
        {done ? t("altContactIs", { contact: done }) : null}
      </Alert>
    );
  }
  return (
    <Card>
      <CardContent className="flex flex-col gap-3 p-5">
        <h2 className="flex items-center gap-2 text-base font-bold">
          <UserRound aria-hidden className="size-5" /> {t("altTitle")}
        </h2>
        <p className="text-sm text-muted">{t("altBody")}</p>
        {open ? (
          <div className="flex flex-col gap-3">
            <Field label={t("altContact")} optional>
              <Input value={preferred} onChange={(e) => setPreferred(e.target.value)} maxLength={200} ltr />
            </Field>
            <Field label={t("altNote")} optional>
              <Textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} rows={3} />
            </Field>
            {error ? <Alert tone="danger">{error.title}</Alert> : null}
            <Button className="self-start" loading={busy} onClick={() => void send()}>
              <Send aria-hidden /> {t("altSend")}
            </Button>
          </div>
        ) : (
          <Button variant="outline" className="self-start" onClick={() => setOpen(true)} data-testid="alt-open">
            <CircleHelp aria-hidden /> {t("altCta")}
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

function Claim({ token, view, onClaimed }: { token: string; view: RoomView; onClaimed: (token: string) => void }) {
  const t = useTranslations("invite");
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState<{ id: string; destination: string } | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Problem | null>(null);
  const ready = name.trim().length > 0 && (phone.trim() || email.trim());

  async function submit(entered = code) {
    if (busy || !ready || (otp && entered.length !== 6)) return;
    setBusy(true);
    setError(null);
    try {
      const res = await call<{ otp_id?: string; destination?: string; invitation_token?: string }>(
        `/room/${token}/claim`,
        {
          method: "POST",
          json: {
            name,
            phone: phone || null,
            email: email || null,
            otp_id: otp?.id ?? null,
            code: otp ? entered : null,
          },
        },
      );
      if (res.invitation_token) onClaimed(res.invitation_token);
      else if (res.otp_id) setOtp({ id: res.otp_id, destination: res.destination ?? "" });
    } catch (e) {
      setError(asProblem(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto flex max-w-xl flex-col gap-5">
      <header>
        <p className="text-sm font-semibold text-product-fg">{t("kicker")}</p>
        <h1 className="mt-1 text-2xl font-bold">{view.title}</h1>
        {view.company ? <p className="text-muted">{t("from", { company: view.company })}</p> : null}
      </header>
      <Card>
        <CardContent className="flex flex-col gap-4 p-5">
          <div>
            <h2 className="text-base font-bold">{t("claimTitle")}</h2>
            <p className="mt-1 text-sm text-muted">{t("claimBody")}</p>
          </div>
          <Field label={t("name")} required>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={120}
              autoComplete="name"
              disabled={busy}
            />
          </Field>
          <Field label={t("phone")}>
            <Input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              maxLength={32}
              inputMode="tel"
              autoComplete="tel"
              ltr
              disabled={Boolean(otp) || busy}
            />
          </Field>
          <Field label={t("email")}>
            <Input
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              maxLength={200}
              type="email"
              autoComplete="email"
              ltr
              disabled={Boolean(otp) || busy}
            />
          </Field>
          {otp ? (
            <div className="flex flex-col gap-2">
              <p className="text-sm text-muted">{t("codeSent", { to: otp.destination })}</p>
              <OtpInput
                value={code}
                disabled={busy}
                onChange={setCode}
                label={t("code")}
                onComplete={(next) => void submit(next)}
              />
            </div>
          ) : null}
          {error ? <Alert tone="danger">{error.title}</Alert> : null}
          <Button
            className="self-start"
            disabled={!ready || (Boolean(otp) && code.length < 6)}
            loading={busy}
            onClick={() => void submit()}
          >
            {view.requires_otp && !otp ? t("sendCode") : t("claimGo")}
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
