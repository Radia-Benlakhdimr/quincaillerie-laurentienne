import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { post, get, refreshSession, setAccessToken } from "./client";
import { takeGuestCart } from "../hooks/guestCart";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [mfa, setMfa] = useState(null); // {required, setup} pour le personnel
  const [ready, setReady] = useState(false);
  const { i18n } = useTranslation();

  // Au chargement : on tente de restaurer la session via le témoin httpOnly.
  useEffect(() => {
    refreshSession()
      .then((data) => {
        if (data) {
          setUser(data.user);
          if (data.mfa_required) setMfa({ required: true, setup: data.mfa_setup_required });
        }
      })
      .finally(() => setReady(true));
  }, []);

  const applyTokens = useCallback(
    async (data) => {
      setAccessToken(data.access_token);
      setUser(data.user);
      if (data.user?.language) i18n.changeLanguage(data.user.language);
      if (data.mfa_required) {
        setMfa({ required: true, setup: data.mfa_setup_required });
      } else {
        setMfa(null);
        const guest = takeGuestCart();
        if (guest.length && data.user.role === "client") {
          await post("/cart/merge", { items: guest }).catch(() => {});
        }
      }
    },
    [i18n],
  );

  const login = useCallback(
    async (email, password) => applyTokens(await post("/auth/login", { email, password })),
    [applyTokens],
  );
  const verifyMfa = useCallback(
    async (code) => applyTokens(await post("/auth/mfa/verify", { code })),
    [applyTokens],
  );

  const logout = useCallback(async () => {
    await post("/auth/logout").catch(() => {});
    setAccessToken(null);
    setUser(null);
    setMfa(null);
  }, []);

  const reloadUser = useCallback(async () => setUser(await get("/me")), []);

  const value = useMemo(
    () => ({ user, ready, mfa, login, verifyMfa, logout, reloadUser, setUser }),
    [user, ready, mfa, login, verifyMfa, logout, reloadUser],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);
