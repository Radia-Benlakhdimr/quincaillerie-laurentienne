import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useState } from "react";
import { useAuth } from "../api/AuthContext";
import ChatWidget from "./ChatWidget";
import CookieBanner from "./CookieBanner";

export default function Layout() {
  const { t, i18n } = useTranslation();
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [q, setQ] = useState("");

  const toggleLang = () => {
    const next = i18n.language === "fr" ? "en" : "fr";
    i18n.changeLanguage(next);
    document.documentElement.lang = next;
  };

  return (
    <>
      <a href="#main" className="skip-link">
        {t("nav.skip")}
      </a>
      <header className="site-header">
        <div className="container header-row">
          <Link to="/" className="logo">
            Quincaillerie Laurentienne
          </Link>
          <form
            role="search"
            className="search"
            onSubmit={(e) => {
              e.preventDefault();
              if (q.trim()) navigate(`/search?q=${encodeURIComponent(q.trim())}`);
            }}
          >
            <label htmlFor="q" className="sr-only">
              {t("nav.search")}
            </label>
            <input
              id="q"
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder={t("nav.search_placeholder")}
            />
            <button className="btn">{t("nav.search")}</button>
          </form>
          <nav aria-label={t("nav.main")} className="header-nav">
            <NavLink to="/catalog">{t("nav.catalog")}</NavLink>
            <NavLink to="/stores">{t("nav.stores")}</NavLink>
            {(!user || user.role === "client") && <NavLink to="/cart">{t("nav.cart")}</NavLink>}
            {user?.role === "client" && <NavLink to="/account/orders">{t("nav.orders")}</NavLink>}
            {user?.role === "admin" && <NavLink to="/admin">{t("nav.admin")}</NavLink>}
            {user ? (
              <>
                <NavLink to="/account/profile">{user.first_name || t("nav.account")}</NavLink>
                <button className="btn-link" onClick={logout}>
                  {t("nav.logout")}
                </button>
              </>
            ) : (
              <NavLink to="/login">{t("nav.login")}</NavLink>
            )}
            <button className="btn-link" onClick={toggleLang} lang={i18n.language === "fr" ? "en" : "fr"}>
              {i18n.language === "fr" ? "English" : "Français"}
            </button>
          </nav>
        </div>
      </header>
      <main id="main" className="container main">
        <Outlet />
      </main>
      <footer className="site-footer">
        <div className="container footer-row">
          <span>© 2026 Quincaillerie Laurentienne — {t("footer.fictional")}</span>
          <Link to="/privacy">{t("footer.privacy")}</Link>
          <span>{t("footer.service")} 450 555-0100</span>
        </div>
      </footer>
      <ChatWidget />
      <CookieBanner />
    </>
  );
}
