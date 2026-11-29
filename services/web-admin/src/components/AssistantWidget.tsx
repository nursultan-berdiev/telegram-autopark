import { useCallback, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  assistantErrText,
  historyOf,
  loadStore,
  newChat,
  saveStore,
  storeKey,
  titleFrom,
  uid,
  updateChat,
  type Chat,
  type ChatMsg,
  type ChatStore,
} from "../lib/chats";
import type { AssistantAnswer, AssistantTurn } from "../lib/types";
import Markdown from "./Markdown";
import { plainText } from "../lib/markdown";

// Бэкенд ассистента (POST /assistant/query) принимает только текст вопроса и
// историю. Кнопки файла и голосового есть, но честно говорят, что не отправят.
const CAN_ATTACH = false;
const CAN_VOICE = false;

const SUGGESTIONS = [
  "Кто сегодня не оплатил?",
  "У кого просрочка по оплате?",
  "Какие машины сейчас свободны?",
  "Неоплаченные штрафы по парку",
];

const NOTICE = {
  attach: "Файлы ассистент пока не принимает — только текст вопроса.",
  voice: "Голосовые ассистент пока не принимает — только текст вопроса.",
};

export function RobotIcon({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="4" y="8" width="16" height="11" rx="3.5" />
      <path d="M12 8V5.2" />
      <circle cx="12" cy="4.2" r="1.2" />
      <path d="M2 12.5v3M22 12.5v3" />
      <circle cx="9" cy="13.2" r="1.3" fill="currentColor" stroke="none" />
      <circle cx="15" cy="13.2" r="1.3" fill="currentColor" stroke="none" />
      <path d="M10 16.4h4" />
    </svg>
  );
}

const Svg = ({ d, size = 18 }: { d: string; size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={d} />
  </svg>
);
const I = {
  close: "M6 6l12 12M18 6L6 18",
  list: "M4 6h16M4 12h16M4 18h10",
  plus: "M12 5v14M5 12h14",
  back: "M15 18l-6-6 6-6",
  send: "M5 12h13M13 6l6 6-6 6",
  clip: "M20.5 11.5l-8.2 8.2a5 5 0 0 1-7-7l8.5-8.5a3.4 3.4 0 0 1 4.8 4.8l-8.3 8.3a1.7 1.7 0 0 1-2.4-2.4l7.6-7.6",
  mic: "M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5 11a7 7 0 0 0 14 0M12 18v3",
  copy: "M9 9h10v11H9zM5 15V4h10",
  trash: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3",
  down: "M6 9l6 6 6-6",
};

const time = (iso: string) => new Date(iso).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });

function dayLabel(iso: string, now = new Date()): string {
  const d = new Date(iso);
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(now) - day(d)) / 86_400_000);
  if (diff === 0) return "Сегодня";
  if (diff === 1) return "Вчера";
  return d.toLocaleDateString("ru-RU", { day: "numeric", month: "long", year: d.getFullYear() === now.getFullYear() ? undefined : "numeric" });
}

function chatWhen(iso: string): string {
  const label = dayLabel(iso);
  return label === "Сегодня" ? time(iso) : label;
}

function Avatar() {
  return (
    <span className="aw-avatar" aria-hidden="true">
      <RobotIcon size={16} />
    </span>
  );
}

// «Печатает…»; на долгом вопросе (ассистент ходит за данными) — подсказка, что ждём.
function Typing() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = window.setTimeout(() => setSlow(true), 15_000);
    return () => window.clearTimeout(t);
  }, []);
  return (
    <div className="aw-row aw-bot">
      <Avatar />
      <div className="aw-bubble aw-typing">
        <span className="aw-dots" aria-hidden="true">
          <i />
          <i />
          <i />
        </span>
        <span className="muted">{slow ? "собираю данные парка…" : "печатает…"}</span>
      </div>
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setDone(true);
      window.setTimeout(() => setDone(false), 1500);
    } catch {
      // буфер обмена недоступен (не HTTPS или запрещено) — молча
    }
  };
  return (
    <button type="button" className="aw-meta-btn" onClick={copy} title="Скопировать ответ">
      <Svg d={I.copy} size={13} />
      {done ? "скопировано" : "копировать"}
    </button>
  );
}

function Message({ m, onRetry }: { m: ChatMsg; onRetry?: () => void }) {
  if (m.role === "user") {
    return (
      <div className="aw-row aw-me">
        <div className="aw-col">
          <div className="aw-bubble">{m.text}</div>
          <div className="aw-meta">{time(m.at)}</div>
        </div>
      </div>
    );
  }
  return (
    <div className="aw-row aw-bot">
      <Avatar />
      <div className="aw-col">
        {m.role === "error" ? (
          <div className="aw-bubble aw-error" role="alert">
            <span>{m.text}</span>
            {onRetry && (
              <button type="button" className="aw-retry" onClick={onRetry}>
                Повторить
              </button>
            )}
          </div>
        ) : (
          <div className="aw-bubble">
            <Markdown text={m.text} />
          </div>
        )}
        <div className="aw-meta">
          {time(m.at)}
          {m.role === "assistant" && <CopyButton text={m.text} />}
        </div>
      </div>
    </div>
  );
}

function Empty({ onPick }: { onPick: (q: string) => void }) {
  return (
    <div className="aw-empty">
      <span className="aw-avatar aw-avatar-lg" aria-hidden="true">
        <RobotIcon size={28} />
      </span>
      <div className="aw-empty-title">Чем помочь?</div>
      <p className="muted">
        Отвечаю по текущим данным парка: кто за рулём, оплаты и долги, штрафы, фотоконтроль, тревоги.
      </p>
      <div className="aw-suggest">
        {SUGGESTIONS.map((s) => (
          <button key={s} type="button" onClick={() => onPick(s)}>
            {s}
          </button>
        ))}
      </div>
    </div>
  );
}

function ChatList({
  chats,
  activeId,
  pending,
  onOpen,
  onNew,
  onDelete,
}: {
  chats: Chat[];
  activeId: string | null;
  pending: Set<string>;
  onOpen: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
}) {
  const shown = chats.filter((c) => c.messages.length > 0);
  return (
    <div className="aw-list">
      <button type="button" className="aw-new" onClick={onNew}>
        <Svg d={I.plus} size={16} />
        Новый чат
      </button>
      {shown.length === 0 && <div className="muted aw-list-empty">Чатов пока нет</div>}
      <ul>
        {shown.map((c) => {
          const last = c.messages[c.messages.length - 1];
          return (
            <li key={c.id} className={c.id === activeId ? "on" : undefined}>
              <button type="button" className="aw-chat" onClick={() => onOpen(c.id)}>
                <span className="aw-chat-top">
                  <span className="aw-chat-title">{c.title}</span>
                  <span className="aw-chat-when">{chatWhen(c.updatedAt)}</span>
                </span>
                <span className="aw-chat-last">
                  {pending.has(c.id) ? "ассистент печатает…" : last.role === "assistant" ? plainText(last.text) : `${last.role === "user" ? "Вы: " : ""}${last.text}`}
                </span>
              </button>
              <button
                type="button"
                className="aw-chat-del"
                title="Удалить чат"
                aria-label={`Удалить чат «${c.title}»`}
                onClick={() => {
                  if (window.confirm(`Удалить чат «${c.title}»?`)) onDelete(c.id);
                }}
              >
                <Svg d={I.trash} size={15} />
              </button>
            </li>
          );
        })}
      </ul>
      <p className="muted aw-list-note">Чаты хранятся в этом браузере.</p>
    </div>
  );
}

// Плавающее окно ассистента: значок в правом нижнем углу на всех страницах.
// Состояние живёт в Layout, поэтому закрытие окна и переходы по страницам
// переписку не теряют; между перезагрузками — localStorage.
export default function AssistantWidget() {
  const { me } = useAuth();
  const key = storeKey(me?.tg_user_id ?? "anon");
  const [store, setStore] = useState<ChatStore>(() => loadStore(key));
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<"chat" | "list">("chat");
  const [pending, setPending] = useState<Set<string>>(() => new Set());
  const [unread, setUnread] = useState(false);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState<string | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const fab = useRef<HTMLButtonElement>(null);
  const seen = useRef({ open, activeId: store.activeId });
  seen.current = { open, activeId: store.activeId };

  // Другой админ в том же браузере — свои чаты.
  const loadedKey = useRef(key);
  useEffect(() => {
    if (loadedKey.current === key) return;
    loadedKey.current = key;
    setStore(loadStore(key));
  }, [key]);
  useEffect(() => saveStore(key, store), [key, store]);

  const active = store.chats.find((c) => c.id === store.activeId) ?? null;
  const busy = active ? pending.has(active.id) : false;
  const draft = active ? drafts[active.id] ?? "" : "";

  // Открытое окно без чата — сразу пустой «Новый чат».
  useEffect(() => {
    if (open && !active) {
      const c = newChat();
      setStore((s) => ({ chats: [c, ...s.chats], activeId: c.id }));
    }
  }, [open, active]);

  useLayoutEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [open, view, active?.id, active?.messages.length, busy]);

  const autosize = useCallback(() => {
    const el = input.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 168)}px`;
  }, []);
  useLayoutEffect(autosize, [draft, open, view, autosize]);

  useEffect(() => {
    if (!open || view !== "chat") return;
    // На телефоне сам фокус открыл бы клавиатуру поверх окна — не трогаем.
    if (window.matchMedia?.("(pointer: coarse)").matches) return;
    input.current?.focus();
  }, [open, view, active?.id]);

  useEffect(() => {
    document.body.classList.toggle("aw-lock", open);
    return () => document.body.classList.remove("aw-lock");
  }, [open]);

  useEffect(() => {
    if (!notice) return;
    const t = window.setTimeout(() => setNotice(null), 4000);
    return () => window.clearTimeout(t);
  }, [notice]);

  const toggle = () => {
    setOpen((o) => !o);
    setUnread(false);
    setView("chat");
  };
  const close = () => {
    setOpen(false);
    fab.current?.focus();
  };

  const ask = async (chatId: string, userMsgId: string, question: string, history: AssistantTurn[]) => {
    setPending((p) => new Set(p).add(chatId));
    try {
      const res = await api.post<AssistantAnswer>("/assistant/query", { question, history });
      const msg: ChatMsg = { id: uid(), role: "assistant", text: res.answer, at: new Date().toISOString() };
      setStore((s) => updateChat(s, chatId, (c) => ({ ...c, updatedAt: msg.at, messages: [...c.messages, msg] })));
      if (!seen.current.open || seen.current.activeId !== chatId) setUnread(true);
    } catch (e) {
      const msg: ChatMsg = { id: uid(), role: "error", text: assistantErrText(e), at: new Date().toISOString() };
      setStore((s) =>
        updateChat(s, chatId, (c) => ({
          ...c,
          messages: [...c.messages.map((m) => (m.id === userMsgId ? { ...m, failed: true } : m)), msg],
        })),
      );
    } finally {
      setPending((p) => {
        const n = new Set(p);
        n.delete(chatId);
        return n;
      });
    }
  };

  const send = (text: string) => {
    if (!active || pending.has(active.id)) return;
    const question = text.trim();
    if (!question) return;
    const at = new Date().toISOString();
    const userMsg: ChatMsg = { id: uid(), role: "user", text: question, at };
    const history = historyOf(active.messages);
    setStore((s) =>
      updateChat(s, active.id, (c) => ({
        ...c,
        title: c.messages.length ? c.title : titleFrom(question),
        updatedAt: at,
        messages: [...c.messages, userMsg],
      })),
    );
    setDrafts((d) => ({ ...d, [active.id]: "" }));
    void ask(active.id, userMsg.id, question, history);
  };

  // Повтор последнего неудачного вопроса: убрать ошибку и спросить заново.
  const retry = (chat: Chat) => {
    if (pending.has(chat.id)) return;
    const msgs = chat.messages;
    const errAt = msgs.length - 1;
    const userAt = errAt - 1;
    if (msgs[errAt]?.role !== "error" || msgs[userAt]?.role !== "user") return;
    const userMsg = msgs[userAt];
    setStore((s) =>
      updateChat(s, chat.id, (c) => ({
        ...c,
        messages: c.messages.slice(0, -1).map((m) => (m.id === userMsg.id ? { ...m, failed: false } : m)),
      })),
    );
    void ask(chat.id, userMsg.id, userMsg.text, historyOf(msgs.slice(0, userAt)));
  };

  const startNew = () => {
    setView("chat");
    // Уже открыт пустой чат — второй не плодим.
    if (active && active.messages.length === 0) return;
    const c = newChat();
    setStore((s) => ({ chats: [c, ...s.chats], activeId: c.id }));
  };

  const openChat = (id: string) => {
    setStore((s) => ({ ...s, activeId: id, chats: s.chats.filter((c) => c.messages.length > 0 || c.id === id) }));
    setView("chat");
    setUnread(false);
  };

  const remove = (id: string) =>
    setStore((s) => {
      const chats = s.chats.filter((c) => c.id !== id);
      return { chats, activeId: s.activeId === id ? null : s.activeId };
    });

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send(draft);
    }
  };

  const chatCount = store.chats.filter((c) => c.messages.length > 0).length;
  const msgs = active?.messages ?? [];
  const lastIsError = msgs[msgs.length - 1]?.role === "error";

  return (
    <>
      {open && (
        <section
          className="aw-panel"
          role="dialog"
          aria-label="ИИ-ассистент"
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              e.stopPropagation();
              close();
            }
          }}
        >
          <header className="aw-head">
            {view === "list" ? (
              <>
                <button type="button" className="aw-icon" aria-label="Назад к чату" onClick={() => setView("chat")}>
                  <Svg d={I.back} />
                </button>
                <div className="aw-title">
                  <b>Чаты</b>
                  <span>{chatCount ? `всего ${chatCount}` : "пока пусто"}</span>
                </div>
              </>
            ) : (
              <>
                <span className="aw-avatar aw-avatar-head" aria-hidden="true">
                  <RobotIcon size={18} />
                </span>
                <div className="aw-title">
                  <b>{active && active.messages.length ? active.title : "Ассистент"}</b>
                  <span>{busy ? "печатает…" : "по данным автопарка"}</span>
                </div>
                <button type="button" className="aw-icon" title="Все чаты" aria-label="Все чаты" onClick={() => setView("list")}>
                  <Svg d={I.list} />
                  {chatCount > 0 && <span className="aw-count">{chatCount}</span>}
                </button>
                <button type="button" className="aw-icon" title="Новый чат" aria-label="Новый чат" onClick={startNew}>
                  <Svg d={I.plus} />
                </button>
              </>
            )}
            <button type="button" className="aw-icon" title="Свернуть" aria-label="Свернуть ассистента" onClick={close}>
              <Svg d={I.close} />
            </button>
          </header>

          {view === "list" ? (
            <ChatList
              chats={store.chats}
              activeId={store.activeId}
              pending={pending}
              onOpen={openChat}
              onNew={startNew}
              onDelete={remove}
            />
          ) : (
            <>
              <div className="aw-scroll" ref={scroller}>
                {msgs.length === 0 && !busy ? (
                  <Empty onPick={send} />
                ) : (
                  <div className="aw-msgs" aria-live="polite">
                    {msgs.map((m, n) => {
                      const prev = msgs[n - 1];
                      const day = dayLabel(m.at);
                      return (
                        <div key={m.id}>
                          {(!prev || dayLabel(prev.at) !== day) && <div className="aw-day">{day}</div>}
                          <Message
                            m={m}
                            onRetry={m.role === "error" && n === msgs.length - 1 && active ? () => retry(active) : undefined}
                          />
                        </div>
                      );
                    })}
                    {busy && <Typing />}
                  </div>
                )}
              </div>

              <div className="aw-compose">
                {notice && (
                  <div className="aw-notice" role="status">
                    {notice}
                  </div>
                )}
                <div className="aw-input">
                  <button
                    type="button"
                    className={`aw-tool${CAN_ATTACH ? "" : " off"}`}
                    title={CAN_ATTACH ? "Приложить файл" : NOTICE.attach}
                    aria-label="Приложить файл"
                    aria-disabled={!CAN_ATTACH}
                    onClick={() => setNotice(NOTICE.attach)}
                  >
                    <Svg d={I.clip} />
                  </button>
                  <textarea
                    ref={input}
                    rows={1}
                    value={draft}
                    placeholder={lastIsError ? "Спросите ещё раз или иначе…" : "Спросите про парк…"}
                    aria-label="Сообщение ассистенту"
                    onChange={(e) => active && setDrafts((d) => ({ ...d, [active.id]: e.target.value }))}
                    onKeyDown={onKey}
                  />
                  <button
                    type="button"
                    className={`aw-tool${CAN_VOICE ? "" : " off"}`}
                    title={CAN_VOICE ? "Записать голосовое" : NOTICE.voice}
                    aria-label="Записать голосовое"
                    aria-disabled={!CAN_VOICE}
                    onClick={() => setNotice(NOTICE.voice)}
                  >
                    <Svg d={I.mic} />
                  </button>
                  <button
                    type="button"
                    className="aw-send"
                    aria-label="Отправить"
                    title="Отправить (Enter)"
                    disabled={busy || !draft.trim()}
                    onClick={() => send(draft)}
                  >
                    <Svg d={I.send} />
                  </button>
                </div>
                <div className="aw-hint">Enter — отправить · Shift+Enter — новая строка</div>
              </div>
            </>
          )}
        </section>
      )}

      <button
        ref={fab}
        type="button"
        className={`aw-fab${open ? " open" : ""}`}
        aria-label={open ? "Свернуть ассистента" : "Открыть ИИ-ассистента"}
        aria-expanded={open}
        title="ИИ-ассистент"
        onClick={toggle}
      >
        {open ? <Svg d={I.down} size={24} /> : <RobotIcon size={26} />}
        {!open && unread && <span className="aw-unread" aria-label="новый ответ" />}
      </button>
    </>
  );
}
