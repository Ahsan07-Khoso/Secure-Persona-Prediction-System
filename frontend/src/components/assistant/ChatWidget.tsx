import { Fragment, useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Bot, CircleAlert, Loader2, MessageCircle, RefreshCw, Send, Trash2, X } from "lucide-react";
import { assistantApi } from "../../api/assistantApi";
import { toApiError } from "../../api/errors";
import { useAuth } from "../../context/AuthContext";
import type { ChatLink } from "../../types/models";
import { cn } from "../../utils/cn";

interface Message {
  id: number;
  from: "user" | "bot";
  text: string;
  links?: ChatLink[];
  /** ISO time the message was added. */
  at: string;
  /** A question whose answer failed to arrive; shown with a Retry button instead of a bot reply. */
  failed?: string;
}

interface Stored {
  messages: Message[];
  suggestions: string[];
}

const MAX_STORED = 60;
const timeFmt = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });
const timeOf = (iso: string) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : timeFmt.format(d);
};

/**
 * The conversation survives a page reload (sessionStorage, this tab only) and is kept per account,
 * so a different user on the same browser never sees it. Storage can be unavailable (private mode,
 * blocked site data), so every access is guarded and the chat still works without it.
 */
const storageKey = (userId: number | undefined) => `spp.chat.${userId ?? "guest"}`;
function loadChat(key: string): Stored | null {
  try {
    const raw = sessionStorage.getItem(key);
    if (!raw) return null;
    const data = JSON.parse(raw) as Stored;
    return Array.isArray(data.messages) && data.messages.length ? data : null;
  } catch {
    return null;
  }
}
function saveChat(key: string, data: Stored) {
  try {
    sessionStorage.setItem(key, JSON.stringify({ ...data, messages: data.messages.slice(-MAX_STORED) }));
  } catch {
    /* storage full or blocked: the chat keeps working in memory */
  }
}
/** Removes every stored account conversation except `keep` (used after sign-out). */
function forgetOtherChats(keep: string) {
  try {
    Object.keys(sessionStorage).filter((k) => k.startsWith("spp.chat.") && k !== keep).forEach((k) => sessionStorage.removeItem(k));
  } catch {
    /* ignore */
  }
}

const GREETING_USER = "Hi! I'm your security assistant. Ask about your persona, alerts, files, risk score, or how anything works.";
const GREETING_ANON = "Hi! Ask me about this system: personas, data protection, signing in or resetting a password.";

/** Renders the reply's small markdown subset as React elements (never as raw HTML). */
function inline(text: string): ReactNode[] {
  const parts: ReactNode[] = [];
  const pattern = /\*\*(.+?)\*\*|\*(.+?)\*/g;
  let last = 0;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(text))) {
    if (match.index > last) parts.push(text.slice(last, match.index));
    parts.push(match[1] !== undefined ? <strong key={match.index}>{match[1]}</strong> : <em key={match.index}>{match[2]}</em>);
    last = match.index + match[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}

function Formatted({ text }: { text: string }) {
  const lines = text.split("\n");
  const blocks: ReactNode[] = [];
  let bullets: string[] = [];
  const flush = (key: number) => {
    if (bullets.length) {
      blocks.push(<ul key={`ul${key}`} className="my-1 list-disc space-y-0.5 pl-5">{bullets.map((b, i) => <li key={i}>{inline(b)}</li>)}</ul>);
      bullets = [];
    }
  };
  lines.forEach((line, i) => {
    if (line.startsWith("- ")) {
      bullets.push(line.slice(2));
    } else {
      flush(i);
      if (line.trim()) blocks.push(<p key={i}>{inline(line)}</p>);
    }
  });
  flush(lines.length);
  return <div className="space-y-1.5">{blocks.map((b, i) => <Fragment key={i}>{b}</Fragment>)}</div>;
}

export function ChatWidget() {
  const { status, user } = useAuth();
  const signedIn = status === "authenticated";
  const key = storageKey(signedIn ? user?.id : undefined);
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const nextId = useRef(1);
  // Which storage key the messages in state belong to; saving waits until they match the current key,
  // so one account's conversation is never written under another account's key.
  const [owner, setOwner] = useState<string | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const defaults = useCallback((): Stored => ({
    messages: [{ id: 0, from: "bot", text: signedIn ? GREETING_USER : GREETING_ANON, at: new Date().toISOString() }],
    suggestions: signedIn
      ? (user?.role === "ADMIN" ? ["Security summary", "Open critical alerts", "Highest risk users", "Model accuracy"]
                                : ["What is my persona?", "Do I have any alerts?", "What is my risk score?", "How do I turn on 2FA?"])
      : ["What is this project?", "What is a persona?", "How are files protected?", "I forgot my password"],
  }), [signedIn, user?.role]);

  // Load this account's conversation (or a fresh greeting) whenever the signed-in user changes.
  // Signing out removes the stored account conversations from this tab.
  useEffect(() => {
    if (status === "loading") return;
    if (!signedIn) forgetOtherChats(key);
    const data = loadChat(key) ?? defaults();
    nextId.current = Math.max(0, ...data.messages.map((m) => m.id)) + 1;
    setMessages(data.messages);
    setSuggestions(data.suggestions);
    setOwner(key);
  }, [key, status, signedIn, defaults]);

  useEffect(() => {
    if (owner === key && messages.length) saveChat(key, { messages, suggestions });
  }, [owner, key, messages, suggestions]);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, sending, open]);

  useEffect(() => {
    if (!open) return undefined;
    inputRef.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const send = async (question: string, retryOf?: number) => {
    setSending(true);
    try {
      const reply = await assistantApi.ask(question);
      setMessages((m) => [...m.filter((x) => x.id !== retryOf),
        { id: nextId.current++, from: "bot", text: reply.reply, links: reply.links, at: new Date().toISOString() }]);
      if (reply.suggestions.length) setSuggestions(reply.suggestions);
    } catch (err) {
      setMessages((m) => [...m.filter((x) => x.id !== retryOf),
        { id: nextId.current++, from: "bot", text: toApiError(err).message, failed: question, at: new Date().toISOString() }]);
    } finally {
      setSending(false);
    }
  };

  const ask = (text: string) => {
    const question = text.trim();
    if (!question || sending) return;
    setInput("");
    setMessages((m) => [...m, { id: nextId.current++, from: "user", text: question, at: new Date().toISOString() }]);
    void send(question);
  };

  const retry = (m: Message) => {
    if (m.failed && !sending) void send(m.failed, m.id);
  };

  const clear = () => {
    const fresh = defaults();
    nextId.current = 1;
    setMessages(fresh.messages);
    setSuggestions(fresh.suggestions);
    inputRef.current?.focus();
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    ask(input);
  };

  return (
    <>
      {open && (
        <section
          role="dialog"
          aria-label="Security assistant"
          className={cn(
            "fixed z-50 flex flex-col overflow-hidden border-line bg-surface shadow-2xl animate-pop-in",
            // Phones: full screen. Larger screens: a panel above the launcher button.
            "inset-0 sm:inset-auto sm:bottom-24 sm:right-4 sm:h-[min(600px,calc(100vh-8rem))] sm:w-[400px] sm:rounded-2xl sm:border",
          )}
        >
          <header className="flex items-center justify-between gap-2 bg-slate-900 px-4 py-3 text-white">
            <div className="flex items-center gap-2.5">
              <span className="rounded-lg bg-blue-600 p-1.5"><Bot className="h-4 w-4" aria-hidden /></span>
              <div>
                <p className="text-sm font-bold leading-tight">Security assistant</p>
                <p className="text-[11px] text-slate-300">Runs on this server · no external AI</p>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button type="button" onClick={clear} disabled={sending || messages.length <= 1}
                      className="rounded-lg p-1.5 hover:bg-white/10 disabled:opacity-40" aria-label="Clear conversation" title="Clear conversation">
                <Trash2 className="h-4 w-4" aria-hidden />
              </button>
              <button type="button" onClick={() => setOpen(false)} className="rounded-lg p-1.5 hover:bg-white/10" aria-label="Close assistant">
                <X className="h-4 w-4" aria-hidden />
              </button>
            </div>
          </header>

          <div ref={listRef} className="flex-1 space-y-3 overflow-y-auto overscroll-contain p-4" aria-live="polite" aria-relevant="additions">
            {messages.map((m) => (
              <div key={m.id} className={cn("flex flex-col", m.from === "user" ? "items-end" : "items-start")}>
                {m.failed ? (
                  <div role="alert" className="flex max-w-[88%] items-start gap-2 rounded-2xl rounded-bl-md border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
                    <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
                    <div className="space-y-1.5">
                      <p>No answer: {m.text}</p>
                      <button type="button" onClick={() => retry(m)} disabled={sending}
                              className="inline-flex items-center gap-1 text-xs font-semibold underline-offset-2 hover:underline disabled:opacity-50">
                        <RefreshCw className="h-3.5 w-3.5" aria-hidden /> Try again
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className={cn("max-w-[88%] break-words rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed",
                    m.from === "user" ? "whitespace-pre-wrap rounded-br-md bg-blue-600 text-white" : "rounded-bl-md bg-subtle text-ink")}>
                    {m.from === "bot" ? <Formatted text={m.text} /> : m.text}
                    {m.links && m.links.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {m.links.map((l) => (
                          <Link key={l.to + l.label} to={l.to} onClick={() => setOpen(false)}
                                className="rounded-full border border-blue-200 bg-white px-2.5 py-1 text-xs font-semibold text-blue-700 hover:bg-blue-50 dark:border-blue-500/40 dark:bg-transparent dark:text-blue-300">
                            {l.label} →
                          </Link>
                        ))}
                      </div>
                    )}
                  </div>
                )}
                <time dateTime={m.at} className="mt-1 px-1 text-[10px] text-ink-muted">{timeOf(m.at)}</time>
              </div>
            ))}
            {sending && (
              <div className="flex items-center gap-2 text-xs text-ink-muted" role="status">
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden /> Assistant is answering…
              </div>
            )}
          </div>

          {suggestions.length > 0 && (
            <div className="flex gap-1.5 overflow-x-auto border-t border-line px-3 py-2" aria-label="Suggested questions">
              {suggestions.map((s) => (
                <button key={s} type="button" onClick={() => ask(s)} disabled={sending}
                        className="shrink-0 rounded-full border border-line bg-surface px-3 py-1 text-xs font-medium text-ink-soft hover:bg-subtle disabled:opacity-50">
                  {s}
                </button>
              ))}
            </div>
          )}

          <form onSubmit={onSubmit} className="flex items-center gap-2 border-t border-line p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
            <input
              ref={inputRef}
              value={input}
              onChange={(e) => setInput(e.target.value.slice(0, 500))}
              placeholder="Ask a question…"
              aria-label="Message"
              maxLength={500}
              className="h-11 flex-1 rounded-xl border border-line bg-surface px-3 text-base sm:h-10 sm:text-sm focus:border-brand-bright focus:outline-none"
            />
            <button type="submit" disabled={!input.trim() || sending} aria-label="Send"
                    className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600 text-white disabled:opacity-50 sm:h-10 sm:w-10">
              <Send className="h-4 w-4" aria-hidden />
            </button>
          </form>
        </section>
      )}

      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-label={open ? "Close assistant" : "Open security assistant"}
        aria-expanded={open}
        className={cn("fixed bottom-5 right-4 z-50 h-14 w-14 items-center justify-center rounded-full bg-blue-600 text-white shadow-xl transition hover:scale-105 hover:bg-blue-700",
          open ? "hidden sm:flex" : "flex")}
      >
        {open ? <X className="h-6 w-6" aria-hidden /> : <MessageCircle className="h-6 w-6" aria-hidden />}
      </button>
    </>
  );
}
