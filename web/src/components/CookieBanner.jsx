import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

// A-PRV-04 : bandeau de consentement. Seul le témoin essentiel (session) est utilisé;
// les témoins de mesure restent désactivés tant que l'utilisateur ne les accepte pas.
const KEY = "ql_cookie_choice";

export default function CookieBanner() {
  const { t } = useTranslation();
  const [choice, setChoice] = useState(() => {
    try {
      return localStorage.getItem(KEY);
    } catch {
      return "essential";
    }
  });
  if (choice) return null;
  const decide = (value) => {
    localStorage.setItem(KEY, value);
    setChoice(value);
  };
  return (
    <div className="cookie-banner" role="dialog" aria-live="polite" aria-label={t("cookies.title")}>
      <p>
        {t("cookies.text")} <Link to="/privacy">{t("cookies.more")}</Link>
      </p>
      <div className="row">
        <button className="btn" onClick={() => decide("essential")}>
          {t("cookies.essential_only")}
        </button>
        <button className="btn btn-primary" onClick={() => decide("all")}>
          {t("cookies.accept_all")}
        </button>
      </div>
    </div>
  );
}
