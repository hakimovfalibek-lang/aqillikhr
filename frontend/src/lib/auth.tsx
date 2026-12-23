import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, type ReactNode } from "react";
import { api, ApiError, EVENT_401, setCsrf } from "./api";
import { lang, picked, setLang } from "./i18n";
import type { Me } from "./types";

interface Auth { me: Me | null; loading: boolean; error: ApiError | null; can: (...p: string[]) => boolean; setMe: (m: Me | null) => void }
const Ctx = createContext<Auth>(null!);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["me"], staleTime: Infinity, retry: false,
    queryFn: async () => {
      try {
        const m = await api.get<Me>("/auth/me");
        setCsrf(m.csrf_token);
        // Hisobda tanlangan til hamma qurilmada bir xil. Hisobda hali tanlanmagan bo'lsa, shu brauzerdagi tanlov hisobga yoziladi
        if (m.user.language_chosen && m.user.language !== lang) setLang(m.user.language);
        else if (!m.user.language_chosen && picked()) void api.put("/auth/preferences", { language: lang }).catch(() => undefined);
        return m;
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
  });
  const setMe = (m: Me | null) => {
    // Hisob yoki tashkilot almashganda oldingi ma'lumotlar xotirada qolmasin
    qc.removeQueries({ predicate: (x) => x.queryKey[0] !== "me" });
    if (m?.user.language_chosen && m.user.language !== lang) setLang(m.user.language);
    setCsrf(m?.csrf_token ?? "");
    qc.setQueryData(["me"], m);
  };
  useEffect(() => {
    const f = () => setMe(null);
    window.addEventListener(EVENT_401, f);
    return () => window.removeEventListener(EVENT_401, f);
  });
  const me = q.data ?? null;
  return <Ctx value={{ me, loading: q.isPending, error: q.error as ApiError | null, setMe, can: (...p) => p.every((x) => me?.permissions.includes(x)) }}>{children}</Ctx>;
}

export const useAuth = () => useContext(Ctx);
export const useMe = () => useContext(Ctx).me!;
