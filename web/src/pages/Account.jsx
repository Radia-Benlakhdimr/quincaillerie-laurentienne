import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api, post, put } from "../api/client";
import { useAuth } from "../api/AuthContext";
import { ErrorBox, Field, Notice } from "../components/ui";

export function Profile() {
  const { t, i18n } = useTranslation();
  const { user, setUser } = useAuth();
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: (body) => put("/me", body),
    onSuccess: (u) => {
      setUser(u);
      i18n.changeLanguage(u.language);
      setSaved(true);
    },
  });
  if (!user) return null;
  return (
    <form
      className="form narrow"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        setSaved(false);
        save.mutate({
          first_name: f.get("first_name"),
          last_name: f.get("last_name"),
          language: f.get("language"),
          marketing_opt_in: f.get("marketing") === "on",
        });
      }}
    >
      <h1>{t("account.profile")}</h1>
      <ErrorBox error={save.error} />
      <Notice>{saved && t("account.saved")}</Notice>
      <p className="muted">{user.email}</p>
      <Field label={t("auth.first_name")}>
        <input name="first_name" defaultValue={user.first_name || ""} required />
      </Field>
      <Field label={t("auth.last_name")}>
        <input name="last_name" defaultValue={user.last_name || ""} required />
      </Field>
      <Field label={t("account.language")}>
        <select name="language" defaultValue={user.language}>
          <option value="fr">Français</option>
          <option value="en">English</option>
        </select>
      </Field>
      <label className="check">
        <input type="checkbox" name="marketing" defaultChecked={user.marketing_opt_in} />
        <span>{t("auth.marketing")}</span>
      </label>
      <button className="btn btn-primary">{t("auth.save")}</button>
      <p>
        <a href="/account/privacy">{t("account.privacy")}</a>
      </p>
    </form>
  );
}

/** A-PRV-02 / A-PRV-03 : exportation et suppression (Loi 25). */
export function PrivacyCenter() {
  const { t } = useTranslation();
  const { setUser } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState(null);

  async function exportData() {
    try {
      const res = await api("/me/export", { raw: true });
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "mes-donnees-quincaillerie-laurentienne.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err);
    }
  }
  async function remove(e) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (!window.confirm(t("privacy.delete_confirm"))) return;
    try {
      await post("/me/delete-request", { password: f.get("password"), confirm: f.get("confirm") });
      setUser(null);
      navigate("/");
    } catch (err) {
      setError(err);
    }
  }
  return (
    <section className="narrow">
      <h1>{t("privacy.title")}</h1>
      <ErrorBox error={error} />
      <h2 className="h3">{t("privacy.export_title")}</h2>
      <p>{t("privacy.export_text")}</p>
      <button className="btn" onClick={exportData}>
        {t("privacy.export")}
      </button>
      <h2 className="h3">{t("privacy.delete_title")}</h2>
      <p>{t("privacy.delete_text")}</p>
      <form className="form" onSubmit={remove}>
        <Field label={t("auth.password")}>
          <input name="password" type="password" autoComplete="current-password" required />
        </Field>
        <Field label={t("privacy.type_confirm")}>
          <input name="confirm" required pattern="SUPPRIMER|DELETE" />
        </Field>
        <button className="btn btn-danger">{t("privacy.delete")}</button>
      </form>
    </section>
  );
}
