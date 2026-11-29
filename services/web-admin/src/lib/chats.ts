// Чаты с ИИ-ассистентом. Бэкенд (/assistant/query) разговоры не хранит: каждый
// вопрос уходит вместе с историей своего чата. Поэтому отдельные чаты держим в
// браузере (localStorage, отдельно на каждого админа) — бэкенд не меняется.
import { ApiError } from "./api";
import type { AssistantTurn } from "./types";

export type MsgRole = "user" | "assistant" | "error";

export interface ChatMsg {
  id: string;
  role: MsgRole;
  text: string;
  at: string; // ISO-время
  failed?: boolean; // вопрос без ответа: в историю модели не идёт
}

export interface Chat {
  id: string;
  title: string;
  createdAt: string;
  updatedAt: string;
  messages: ChatMsg[];
}

export interface ChatStore {
  chats: Chat[]; // свежие сверху
  activeId: string | null;
}

// Как HISTORY_LIMIT в боте (services/bot/app/handlers/ai_query.py): контекст
// держим, но не даём промпту расти бесконечно.
export const HISTORY_LIMIT = 20;
export const MAX_CHATS = 30;
const TITLE_LEN = 48;
export const NEW_CHAT_TITLE = "Новый чат";

export const storeKey = (tgUserId: number | string) => `autopark-assistant:${tgUserId}`;

export function uid(): string {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

export function newChat(now = new Date()): Chat {
  const at = now.toISOString();
  return { id: uid(), title: NEW_CHAT_TITLE, createdAt: at, updatedAt: at, messages: [] };
}

export function titleFrom(question: string): string {
  const line = question.replace(/\s+/g, " ").trim();
  return line.length > TITLE_LEN ? `${line.slice(0, TITLE_LEN - 1).trimEnd()}…` : line;
}

// Реплики для модели: только удачные вопросы и ответы, последние HISTORY_LIMIT.
export function historyOf(messages: ChatMsg[]): AssistantTurn[] {
  const turns = messages
    .filter((m) => (m.role === "user" && !m.failed) || m.role === "assistant")
    .map((m) => ({ role: m.role as AssistantTurn["role"], text: m.text }));
  return turns.slice(-HISTORY_LIMIT);
}

function isMsg(m: unknown): m is ChatMsg {
  if (!m || typeof m !== "object") return false;
  const o = m as Record<string, unknown>;
  return (
    typeof o.id === "string" &&
    typeof o.text === "string" &&
    typeof o.at === "string" &&
    (o.role === "user" || o.role === "assistant" || o.role === "error")
  );
}

function isChat(c: unknown): c is Chat {
  if (!c || typeof c !== "object") return false;
  const o = c as Record<string, unknown>;
  return (
    typeof o.id === "string" &&
    typeof o.title === "string" &&
    typeof o.createdAt === "string" &&
    typeof o.updatedAt === "string" &&
    Array.isArray(o.messages)
  );
}

// Битое или чужое содержимое хранилища не должно ронять админку.
export function parseStore(raw: string | null): ChatStore {
  try {
    const data = raw ? JSON.parse(raw) : null;
    const chats = Array.isArray(data?.chats)
      ? (data.chats as unknown[]).filter(isChat).map((c) => ({ ...c, messages: c.messages.filter(isMsg) }))
      : [];
    const activeId = chats.some((c) => c.id === data?.activeId) ? (data.activeId as string) : chats[0]?.id ?? null;
    return { chats, activeId };
  } catch {
    return { chats: [], activeId: null };
  }
}

export function loadStore(key: string): ChatStore {
  try {
    return parseStore(localStorage.getItem(key));
  } catch {
    return { chats: [], activeId: null };
  }
}

export function saveStore(key: string, store: ChatStore): void {
  // Пустые черновики «Новый чат» не храним — их и так создаёт кнопка.
  const chats = store.chats.filter((c) => c.messages.length > 0).slice(0, MAX_CHATS);
  try {
    localStorage.setItem(key, JSON.stringify({ chats, activeId: store.activeId }));
  } catch {
    // переполнено или запрещено (приватный режим) — чат работает до перезагрузки
  }
}

export function clearStore(key: string): void {
  try {
    localStorage.removeItem(key);
  } catch {
    // нечего чистить
  }
}

// Чат с изменёнными сообщениями поднимается наверх списка.
export function updateChat(store: ChatStore, id: string, fn: (c: Chat) => Chat): ChatStore {
  const target = store.chats.find((c) => c.id === id);
  if (!target) return store;
  const next = fn(target);
  return { ...store, chats: [next, ...store.chats.filter((c) => c.id !== id)] };
}

// Понятный текст вместо сырого сообщения («Unauthorized», «Failed to fetch»).
export function assistantErrText(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 401 || e.status === 403) return "Нет доступа к ассистенту — войдите заново.";
    if (e.status >= 500) return "Ассистент временно недоступен, попробуйте позже.";
    return e.message; // осмысленные 4xx (например, валидация) показываем как есть
  }
  return "Не удалось связаться с сервером.";
}
