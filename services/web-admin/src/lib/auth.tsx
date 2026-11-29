import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "./api";
import { clearStore, storeKey } from "./chats";
import type { Section, WhoAmI } from "./types";

interface AuthCtx {
  me: WhoAmI | null;
  loading: boolean;
  logout: () => Promise<void>;
}

const Ctx = createContext<AuthCtx>({ me: null, loading: true, logout: async () => {} });

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<WhoAmI | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get<WhoAmI>("/whoami")
      .then(setMe)
      .catch(() => setMe(null))
      .finally(() => setLoading(false));
  }, []);

  const logout = async () => {
    try {
      await api.post("/web-logout");
    } catch {
      // даже если запрос не прошёл — считаем себя вышедшими локально
    }
    // Переписка с ассистентом лежит в браузере — после «Выйти» не оставляем её тут.
    if (me) clearStore(storeKey(me.tg_user_id));
    setMe(null);
  };

  return <Ctx.Provider value={{ me, loading, logout }}>{children}</Ctx.Provider>;
}

export const useAuth = () => useContext(Ctx);

// Можно ли править в разделе. Только чтобы не показывать бесполезные кнопки —
// право всё равно проверяет сервер.
export function useCan(section: Section): boolean {
  const { me } = useAuth();
  return Boolean(me && (me.is_owner || me.permissions?.includes(section)));
}

// Для общих кнопок: без раздела — можно всегда (хук вызывается без условий).
export function useCanMaybe(section?: Section): boolean {
  const { me } = useAuth();
  if (!section) return true;
  return Boolean(me && (me.is_owner || me.permissions?.includes(section)));
}
