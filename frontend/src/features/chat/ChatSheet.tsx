import { useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  ClipboardList, ExternalLink, FileSearch, ListChecks, MessageCircle, Plus, SearchX, Send, Trash2, Wand2, type LucideIcon,
} from "lucide-react";
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { useMatch, useNavigate } from "react-router-dom";
import { api, cleanProfile, streamChat } from "../../api/client";
import type { ChatAction, ChatCitation, ProfileValue } from "../../api/types";
import { Disclaimer } from "../../components/Common";
import { Drawer } from "../../components/Drawer";
import { cx, isSet } from "../../lib/format";
import { createSessionStore, profileStore, toggleTracked, trackedStore, useStore } from "../../state/store";

type Msg = {
  role: "user" | "assistant";
  content: string;
  citations?: ChatCitation[];
  actions?: ChatAction[];
  notInSource?: boolean;
  /** Language the answer is written in; citations always quote the official English. */
  lang?: "en" | "hi" | "ta";
  error?: boolean;
  pending?: boolean;
};
const chatStore = createSessionStore<Msg[]>("ss.chat", []);

/** Very small renderer: paragraphs, "- " bullets, **bold**, and [n] citation markers as chips. No HTML, no links. */
function renderAnswer(text: string, citations: ChatCitation[], onCite: (c: ChatCitation) => void, citeLabel: (c: ChatCitation) => string): ReactNode {
  const inline = (line: string, key: string) =>
    line.split(/(\*\*[^*]+\*\*|\[\d+\])/g).map((part, i) => {
      const k = `${key}-${i}`;
      const bold = part.match(/^\*\*([^*]+)\*\*$/);
      if (bold) return <strong key={k}>{bold[1]}</strong>;
      const cite = part.match(/^\[(\d+)\]$/);
      if (cite) {
        const c = citations.find((x) => x.n === Number(cite[1]));
        if (c) return (
          <button key={k} onClick={() => onCite(c)} className="mx-0.5 inline-grid h-5 min-w-5 place-items-center rounded-md bg-brand px-1 align-text-top text-[11px] font-bold text-on-brand"
            aria-label={citeLabel(c)} data-testid="citation-inline">{c.n}</button>
        );
      }
      return <Fragment key={k}>{part}</Fragment>;
    });
  const blocks = text.split(/\n{2,}/);
  return blocks.map((b, bi) => {
    const lines = b.split("\n");
    if (lines.every((l) => /^\s*[-*]\s+/.test(l))) {
      return <ul key={bi} className="my-2 list-disc space-y-1 pl-5">{lines.map((l, li) => <li key={li}>{inline(l.replace(/^\s*[-*]\s+/, ""), `${bi}-${li}`)}</li>)}</ul>;
    }
    return <p key={bi} className="my-2">{lines.map((l, li) => <Fragment key={li}>{li > 0 && <br />}{inline(l, `${bi}-${li}`)}</Fragment>)}</p>;
  });
}

const ACTION_ICON: Record<ChatAction["type"], LucideIcon> = {
  open_scheme: FileSearch, open_official: ExternalLink, apply: Send, view_eligibility: ListChecks,
  add_to_checklist: Plus, open_checklist: ClipboardList, run_what_if: Wand2, answer_follow_up: MessageCircle, search: FileSearch,
};

export default function ChatSheet() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const schemeMatch = useMatch("/schemes/:slug");
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useStore(chatStore);
  const [profile] = useStore(profileStore);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => { endRef.current?.scrollIntoView({ block: "end" }); }, [messages]);

  const send = async (text: string) => {
    const content = text.trim().slice(0, 2000);
    if (!content || busy) return;
    const history = [...chatStore.get().filter((m) => !m.error && !m.pending), { role: "user" as const, content }];
    setMessages([...history, { role: "assistant", content: "", pending: true }]);
    setInput("");
    setBusy(true);
    abort.current = new AbortController();
    const body = {
      messages: history.slice(-20).map(({ role, content }) => ({ role, content: content || "…" })),
      profile: isSet(profile.state as ProfileValue) ? cleanProfile(profile) : undefined,
      language: (["en", "hi", "ta"].includes(i18n.language) ? i18n.language : "en"),
      context: { scheme_id: schemeMatch?.params.slug ?? null, page: window.location.pathname.slice(0, 200) },
    };
    let draft = "";
    const update = (m: Partial<Msg>) => chatStore.set((all) => [...all.slice(0, -1), { ...all[all.length - 1], ...m }]);
    try {
      for await (const ev of streamChat(body, abort.current.signal)) {
        if (ev.event === "token") { draft += ev.data.text; update({ content: draft }); }
        else if (ev.event === "final") {
          update({ content: ev.data.answer_markdown, citations: ev.data.citations, actions: ev.data.actions, notInSource: ev.data.not_in_source,
            lang: ev.data.answer_language, pending: false });
        } else if (ev.event === "error") update({ content: t("chat.error"), error: true, pending: false });
      }
    } catch (e) {
      if ((e as Error).name !== "AbortError") update({ content: t("chat.error"), error: true, pending: false });
    } finally {
      chatStore.set((all) => all.map((m) => (m.pending ? { ...m, pending: false } : m)));
      setBusy(false);
    }
  };

  const go = (href: string, state?: unknown) => { navigate(href, { state }); if (window.innerWidth < 1024) setOpen(false); };
  const runAction = async (a: ChatAction) => {
    switch (a.type) {
      case "add_to_checklist": {
        const key = a.slug ?? a.scheme_id;
        if (!key) return;
        const d = await qc.fetchQuery({ queryKey: ["scheme", key], queryFn: () => api.scheme(key), staleTime: 3_600_000 });
        if (!trackedStore.get().some((s) => s.scheme_id === d.scheme_id)) toggleTracked({ scheme_id: d.scheme_id, slug: d.slug, scheme_name: d.scheme_name });
        return;
      }
      case "run_what_if": return go("/results?whatif=1", a.attribute ? { whatif: { attribute: a.attribute, value: a.value } } : undefined);
      case "search": return go(`/schemes?q=${encodeURIComponent(a.query ?? "")}`);
      default: if (a.href) go(a.href);
    }
  };

  const suggestions = [t("chat.suggest.1"), t("chat.suggest.2"), t("chat.suggest.3")];

  return (
    <>
      <motion.button
        initial={{ scale: 0.8, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
        className="fixed bottom-5 right-5 z-40 inline-flex items-center gap-2 rounded-full bg-brand px-5 py-3.5 font-semibold text-on-brand shadow-2xl hover:bg-brand-strong no-print"
        onClick={() => setOpen(true)} aria-haspopup="dialog" data-testid="chat-open"
      >
        <MessageCircle aria-hidden className="h-5 w-5" />
        <span className="hidden sm:inline">{t("chat.open")}</span>
        <span className="sr-only sm:hidden">{t("chat.open")}</span>
      </motion.button>

      <Drawer open={open} onClose={() => { abort.current?.abort(); setOpen(false); }} title={t("chat.title")} width="max-w-lg" testId="chat-sheet"
        footer={
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); void send(input); }}>
            <label className="sr-only" htmlFor="chat-input">{t("chat.placeholder")}</label>
            <input id="chat-input" data-autofocus className="input" value={input} onChange={(e) => setInput(e.target.value)} maxLength={2000}
              placeholder={t("chat.placeholder")} autoComplete="off" data-testid="chat-input" />
            <button className="btn-primary px-3" type="submit" disabled={busy || !input.trim()} aria-label={t("chat.send")} data-testid="chat-send">
              <Send aria-hidden className="h-4 w-4" />
            </button>
          </form>
        }>
        <Disclaimer className="mb-4">{t("disclaimers.chat")}</Disclaimer>
        {messages.length === 0 && (
          <div className="space-y-2">
            <p className="text-sm text-muted">{t("chat.empty")}</p>
            {suggestions.map((s) => (
              <button key={s} className="block w-full rounded-xl border border-line px-3 py-2 text-left text-sm hover:bg-raised" onClick={() => void send(s)}>{s}</button>
            ))}
          </div>
        )}
        <ol className="space-y-4" aria-live="polite" aria-relevant="additions text">
          {messages.map((m, i) => (
            <li key={i} className={cx("flex", m.role === "user" ? "justify-end" : "justify-start")}>
              {m.role === "user" ? (
                <div className="max-w-[85%] rounded-2xl rounded-br-md bg-brand px-4 py-2.5 text-sm text-on-brand">{m.content}</div>
              ) : (
                <div className={cx("max-w-[95%] rounded-2xl rounded-bl-md border px-4 py-2.5 text-sm",
                  m.notInSource ? "border-dashed border-unknown/70 bg-unknown/5" : m.error ? "border-fail/50 bg-fail/5" : "border-line bg-raised/60")}
                  data-testid={m.notInSource ? "chat-not-in-source" : "chat-answer"}>
                  {m.notInSource && (
                    <p className="mb-1 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-unknown">
                      <SearchX aria-hidden className="h-4 w-4" />{t("chat.not_in_source")}
                    </p>
                  )}
                  {m.pending && !m.content ? (
                    <span className="inline-flex gap-1 py-1" role="status" aria-label={t("chat.thinking")}>
                      {[0, 1, 2].map((d) => <motion.span key={d} className="h-2 w-2 rounded-full bg-muted" animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1, delay: d * 0.15 }} />)}
                    </span>
                  ) : <div lang={m.lang ?? "en"}>{renderAnswer(m.content, m.citations ?? [], (c) => go(c.href), (c) => t("chat.cite_label", { n: c.n, name: c.scheme_name }))}</div>}
                  {!!m.citations?.length && m.lang && m.lang !== "en" && (
                    <div className="mt-3 border-t border-line pt-2" data-testid="chat-official-english">
                      <p className="text-xs font-semibold text-muted">{t("translate.official_english")}</p>
                      <ol className="mt-1.5 space-y-1.5">
                        {m.citations.map((c) => (
                          <li key={c.n} className="flex gap-2 text-xs">
                            <span className="grid h-4 min-w-4 place-items-center rounded bg-brand px-1 text-[10px] font-bold text-on-brand">{c.n}</span>
                            <blockquote lang="en" className="border-l-2 border-marigold pl-2 italic">“{c.quote}”</blockquote>
                          </li>
                        ))}
                      </ol>
                    </div>
                  )}
                  {!!m.citations?.length && (
                    <div className="mt-3 border-t border-line pt-2">
                      <p className="text-xs font-semibold text-muted">{t("chat.sources")}</p>
                      <ul className="mt-1.5 flex flex-wrap gap-1.5">
                        {m.citations.map((c) => (
                          <li key={c.n}>
                            <button className="chip max-w-full hover:border-brand" onClick={() => go(c.href)} title={c.quote} data-testid="citation-chip">
                              <span className="grid h-4 min-w-4 place-items-center rounded bg-brand px-1 text-[10px] font-bold text-on-brand">{c.n}</span>
                              <span className="truncate"><span lang="en">{c.scheme_name}</span> · {t(`section_type.${c.section_type}`, { defaultValue: c.section_type.replace(/_/g, " ") })}</span>
                            </button>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {!!m.actions?.length && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {m.actions.map((a, ai) => {
                        const Icon = ACTION_ICON[a.type] ?? FileSearch;
                        // External URLs come only from the database via the backend (rule 11).
                        if ((a.type === "apply" || a.type === "open_official") && a.url) {
                          return (
                            <a key={ai} href={a.url} target="_blank" rel="noopener noreferrer" className={cx("btn-sm", a.type === "apply" ? "btn-primary" : "btn-ghost")} data-testid="chat-action">
                              <Icon aria-hidden className="h-3.5 w-3.5" />{a.label}<span className="sr-only">{t("common.opens_new_tab")}</span>
                            </a>
                          );
                        }
                        return (
                          <button key={ai} className="btn-ghost btn-sm" onClick={() => void runAction(a)} data-testid="chat-action" data-action={a.type}>
                            <Icon aria-hidden className="h-3.5 w-3.5" />{a.label}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}
            </li>
          ))}
        </ol>
        <div ref={endRef} />
        {messages.length > 0 && (
          <button className="btn-ghost btn-sm mt-4" onClick={() => setMessages([])}><Trash2 aria-hidden className="h-3.5 w-3.5" />{t("chat.clear")}</button>
        )}
      </Drawer>
    </>
  );
}
