"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useLocale, useMessages } from "@/i18n/client";
import { formatDate } from "@/i18n/format";
import { ApiError } from "@/lib/api-client";
import { isSignedIn, loginUrl } from "@/lib/auth/guard";
import { useAuth } from "@/lib/auth/provider";
import { askQuestion, fetchMyQuestions, fetchQuestions, QUESTION_MAX, questionProblem, type MyQuestions, type Question } from "@/lib/questions";

const PAGE = 5;

/** Questions under a product (DEC-31): the answered ones, and the signed-in customer's own. */
export function ProductQuestions({ productId }: { productId: string }) {
  const t = useMessages().questions;
  const [items, setItems] = useState<Question[]>([]);
  const [total, setTotal] = useState<number | null>(null);
  const [page, setPage] = useState(1);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetchQuestions(productId, 1, PAGE, controller.signal)
      .then((result) => { if (!controller.signal.aborted) { setItems(result.items); setTotal(result.total); setPage(1); setFailed(false); } })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [productId]);

  async function more() {
    setBusy(true);
    try {
      const next = await fetchQuestions(productId, page + 1, PAGE);
      setItems((shown) => [...shown, ...next.items.filter((q) => !shown.some((s) => s.id === q.id))]);
      setPage(page + 1); setTotal(next.total);
    } catch { setFailed(true); }
    finally { setBusy(false); }
  }

  return <section id="questions" aria-labelledby="questions-title" className="mt-16 border-t border-rule pt-10">
    <h2 id="questions-title" className="text-2xl font-bold text-ink">{t.title}</h2>
    <div className="mt-6 grid gap-10 lg:grid-cols-[7fr_5fr] lg:gap-14">
      <div>
        {failed && <p role="alert" className="text-sm text-bad">{t.loadFailed}</p>}
        {total === 0 && <p className="text-sm text-ink-soft">{t.none}</p>}
        {items.length > 0 && <ul className="divide-y divide-rule border-y border-rule">{items.map((q) => <QuestionItem key={q.id} item={q} />)}</ul>}
        {total !== null && items.length < total && <button type="button" className="btn-secondary mt-4" disabled={busy} onClick={() => void more()}>{t.more}</button>}
      </div>
      <AskBox productId={productId} />
    </div>
  </section>;
}

function QuestionItem({ item, note }: { item: Question; note?: string }) {
  const m = useMessages();
  const locale = useLocale();
  const t = m.questions;
  return <li className="py-4">
    <p className="text-sm font-semibold text-ink"><span aria-hidden="true" className="mr-2 text-cobalt">{t.q}</span><span className="sr-only">{t.questionLabel} </span><span className="whitespace-pre-line break-words">{item.question}</span></p>
    <p className="mt-1 text-xs text-muted">{item.authorName ?? m.reviews.customer} · {formatDate(item.createdAt, locale)}{note ? ` · ${note}` : ""}</p>
    {item.answer && <div className="mt-3 rounded-lg bg-plate px-4 py-3">
      <p className="text-sm text-ink-soft"><span aria-hidden="true" className="mr-2 font-semibold text-ink">{t.a}</span><span className="sr-only">{t.answerLabel} </span><span className="whitespace-pre-line break-words">{item.answer}</span></p>
      {item.answeredAt && <p className="mt-1 text-xs text-muted">{t.shop} · {formatDate(item.answeredAt, locale)}</p>}
    </div>}
  </li>;
}

/** Asking: a form for a signed-in customer, with their own questions under it. */
function AskBox({ productId }: { productId: string }) {
  const m = useMessages();
  const t = m.questions;
  const auth = useAuth();
  const pathname = usePathname();
  const signedIn = isSignedIn(auth.state);
  const role = auth.state.user?.role;
  const { authorizedRequest } = auth;
  const [mine, setMine] = useState<MyQuestions | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((n) => n + 1), []);

  useEffect(() => {
    if (!signedIn || role !== "CUSTOMER") return;
    const controller = new AbortController();
    fetchMyQuestions(authorizedRequest, productId, controller.signal)
      .then((found) => { if (!controller.signal.aborted) setMine(found); })
      .catch(() => { /* The answered questions still show. */ });
    return () => controller.abort();
  }, [signedIn, role, authorizedRequest, productId, tick]);

  if (auth.state.status === "anonymous") return <p className="text-sm text-ink-soft">{t.signIn} <Link href={loginUrl(pathname)} className="text-link">{m.reviews.signInLink}</Link></p>;
  if (!signedIn) return null;
  if (role === "ADMIN") return <p className="text-sm text-muted">{t.adminNote} <Link href="/admin/questions" className="text-link">{t.adminLink}</Link></p>;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const wrong = questionProblem(text);
    if (wrong) { setProblem(t.problems[wrong]); return; }
    setBusy(true); setProblem(null); setSent(false);
    try {
      await askQuestion(authorizedRequest, productId, text);
      setText(""); setSent(true); reload();
    } catch (e) {
      setProblem(e instanceof ApiError && e.code === "QUESTION_LIMIT" ? t.problems.limit : e instanceof ApiError && e.code === "NOT_FOUND" ? t.problems.unavailable : t.problems.generic);
    } finally { setBusy(false); }
  }

  const canAsk = mine?.canAsk ?? true;
  return <div>
    <div className="rounded-[10px] bg-white p-5 ring-1 ring-rule">
      <h3 className="font-semibold text-ink">{t.ask}</h3>
      <p className="mt-1 text-sm text-ink-soft">{t.askHint}</p>
      {canAsk ? <form onSubmit={(e) => void submit(e)} noValidate className="mt-3 space-y-3">
        <label className="field-label">{t.yourQuestion}
          <textarea name="question" className="field" rows={3} maxLength={QUESTION_MAX} value={text} disabled={busy} onChange={(e) => setText(e.target.value)} aria-describedby={problem ? "question-problem" : undefined} />
        </label>
        <p className="text-xs text-muted">{t.left(QUESTION_MAX - text.length)}</p>
        <button className="btn-primary" disabled={busy}>{busy ? t.sending : t.send}</button>
      </form> : <p className="mt-3 text-sm text-muted">{t.problems.limit}</p>}
      {sent && <p role="status" className="mt-3 text-sm text-ok">{t.sent}</p>}
      {problem && <p id="question-problem" role="alert" className="mt-3 text-sm text-bad">{problem}</p>}
    </div>
    {mine && mine.items.length > 0 && <div className="mt-6">
      <h3 className="font-semibold text-ink">{t.yours}</h3>
      <ul className="divide-y divide-rule">{mine.items.map((q) => <QuestionItem key={q.id} item={q} note={q.isHidden ? t.hidden : q.answer ? undefined : t.waiting} />)}</ul>
    </div>}
  </div>;
}
