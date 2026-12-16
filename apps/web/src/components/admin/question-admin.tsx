"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { SessionGate, type Session } from "@/components/order-session";
import { useLocale, useMessages } from "@/i18n/client";
import { adminErrorText } from "@/i18n/errors";
import { formatDateTime } from "@/i18n/format";
import { ANSWER_MAX, answerQuestion, fetchAdminQuestions, moderateQuestion, questionProblem, type AdminQuestion, type AdminQuestionPage, type QuestionState } from "@/lib/questions";

export function QuestionAdmin() {
  return <SessionGate admin>{(session) => <Questions session={session} />}</SessionGate>;
}

type Filter = "PENDING" | "ANSWERED" | "HIDDEN" | "all";
const FILTERS: Filter[] = ["PENDING", "ANSWERED", "HIDDEN", "all"];

function Questions({ session }: { session: Session }) {
  const m = useMessages();
  const t = m.admin.questions;
  const [filter, setFilter] = useState<Filter>("PENDING");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<AdminQuestionPage | null>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [tick, setTick] = useState(0);
  const [done, setDone] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const state: QuestionState | null = filter === "all" ? null : filter;
    fetchAdminQuestions(session.request, { page, state }, controller.signal)
      .then((result) => { if (!controller.signal.aborted) { setData(result); setLoadError(null); } })
      .catch((e: unknown) => { if (!controller.signal.aborted) setLoadError(e); });
    return () => controller.abort();
  }, [session.request, page, filter, tick]);
  const reload = useCallback(() => setTick((n) => n + 1), []);
  const changed = useCallback((text: string) => { setDone(text); reload(); }, [reload]);

  const pages = data ? Math.max(1, Math.ceil(data.total / data.pageSize)) : 1;
  return <section className="panel" aria-labelledby="question-list">
    <div className="flex flex-wrap items-end justify-between gap-4">
      <h2 id="question-list" className="text-xl font-bold">{t.title}</h2>
      <div className="flex items-end gap-3">
        <label className="field-label">{t.filter}
          <select className="field mt-1" value={filter} onChange={(e) => { setFilter(e.target.value as Filter); setPage(1); setDone(null); }}>
            {FILTERS.map((f) => <option key={f} value={f}>{t.filters[f]}</option>)}
          </select>
        </label>
        <button type="button" className="btn-secondary" onClick={reload}>{m.admin.common.reload}</button>
      </div>
    </div>
    {done && <p role="status" className="alert-info mt-4">{done}</p>}
    {loadError !== null ? <p role="alert" className="alert-error mt-4">{adminErrorText(loadError, t.loadFailed, m)}</p>
      : data === null ? <p role="status" className="mt-4 text-sm text-ink-soft">{t.loading}</p>
      : data.items.length === 0 ? <p className="mt-4 text-sm text-ink-soft">{t.empty}</p>
      : <ul className="mt-4 divide-y divide-rule">{data.items.map((q) => <QuestionRow key={q.id} item={q} session={session} onChanged={changed} />)}</ul>}
    {data && data.total > data.pageSize && <div className="mt-4 flex items-center justify-between gap-3 text-sm">
      <button type="button" className="btn-secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>{t.previous}</button>
      <span className="text-muted">{t.page(page, pages, data.total)}</span>
      <button type="button" className="btn-secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>{t.next}</button>
    </div>}
  </section>;
}

function QuestionRow({ item, session, onChanged }: { item: AdminQuestion; session: Session; onChanged: (text: string) => void }) {
  const m = useMessages();
  const locale = useLocale();
  const t = m.admin.questions;
  const [answer, setAnswer] = useState(item.answer ?? "");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const field = `answer-${item.id}`;

  async function save() {
    const wrong = questionProblem(answer, ANSWER_MAX);
    if (wrong) { setProblem(t.problems[wrong]); return; }
    setBusy(true); setProblem(null);
    try { await answerQuestion(session.request, item.id, answer); onChanged(t.answered); }
    catch (e) { setProblem(adminErrorText(e, t.updateFailed, m)); }
    finally { setBusy(false); }
  }
  async function toggle() {
    setBusy(true); setProblem(null);
    try { const saved = await moderateQuestion(session.request, item.id, !item.isHidden); onChanged(saved.isHidden ? t.hiddenDone : t.shownDone); }
    catch (e) { setProblem(adminErrorText(e, t.updateFailed, m)); }
    finally { setBusy(false); }
  }

  const state = item.isHidden ? t.states.HIDDEN : item.answer ? t.states.ANSWERED : t.states.PENDING;
  return <li className="py-5" data-question-id={item.id}>
    <div className="flex flex-wrap items-baseline justify-between gap-2">
      <Link href={`/products/${item.productId}`} className="text-link text-sm">{item.productName}</Link>
      <span className="text-xs text-muted">{item.authorName ?? m.reviews.customer} · {formatDateTime(item.createdAt, locale)} · <span className="font-semibold">{state}</span></span>
    </div>
    <p className="mt-2 whitespace-pre-line break-words font-medium text-ink">{item.question}</p>
    <label htmlFor={field} className="field-label mt-3 block">{item.answer ? t.editAnswer : t.answer}</label>
    <textarea id={field} className="field" rows={3} maxLength={ANSWER_MAX} value={answer} disabled={busy} onChange={(e) => setAnswer(e.target.value)} />
    <div className="mt-2 flex flex-wrap items-center gap-4">
      <button type="button" className="btn-primary" disabled={busy} onClick={() => void save()}>{t.save}</button>
      <button type="button" className="text-link text-sm" disabled={busy} onClick={() => void toggle()}>{item.isHidden ? t.show : t.hide}</button>
    </div>
    {problem && <p role="alert" className="mt-2 text-sm text-bad">{problem}</p>}
  </li>;
}
