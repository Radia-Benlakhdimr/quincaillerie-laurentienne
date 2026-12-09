import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { QRCodeSVG } from "qrcode.react";
import { post } from "../api/client";
import { useAuth } from "../api/AuthContext";
import { ErrorBox, Field, Notice } from "../components/ui";

function safeNext(next) {
  // Redirection ouverte interdite : seulement des chemins internes.
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

export function Login() {
  const { t } = useTranslation();
  const { login } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await login(f.get("email"), f.get("password"));
      navigate(safeNext(params.get("next")));
    } catch (err) {
      if (err.code === "mfa_required") navigate("/mfa");
      setError(err);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="form narrow" onSubmit={submit} noValidate>
      <h1>{t("auth.login_title")}</h1>
      <ErrorBox error={error} />
      <Field label={t("auth.email")}>
        <input name="email" type="email" autoComplete="email" required />
      </Field>
      <Field label={t("auth.password")}>
        <input name="password" type="password" autoComplete="current-password" required />
      </Field>
      <button className="btn btn-primary" disabled={busy}>
        {t("auth.login")}
      </button>
      <p className="small">
        <Link to="/forgot-password">{t("auth.forgot")}</Link> ·{" "}
        <Link to="/register">{t("auth.create_account")}</Link>
      </p>
    </form>
  );
}

export function Mfa() {
  const { t } = useTranslation();
  const { mfa, verifyMfa, user } = useAuth();
  const navigate = useNavigate();
  const [setup, setSetup] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (mfa?.setup) post("/auth/mfa/setup").then(setSetup).catch(setError);
  }, [mfa]);

  if (!user) return <Link to="/login">{t("auth.login")}</Link>;
  async function submit(e) {
    e.preventDefault();
    try {
      await verifyMfa(new FormData(e.currentTarget).get("code").replaceAll(" ", ""));
      navigate(user.role === "admin" ? "/admin" : "/");
    } catch (err) {
      setError(err);
    }
  }
  return (
    <form className="form narrow" onSubmit={submit}>
      <h1>{t("auth.mfa_title")}</h1>
      <p>{mfa?.setup ? t("auth.mfa_setup") : t("auth.mfa_verify")}</p>
      {setup && (
        <div className="mfa-setup">
          <QRCodeSVG value={setup.otpauth_uri} size={180} aria-label="QR" />
          <p className="small">
            {t("auth.mfa_secret")} <code>{setup.secret}</code>
          </p>
        </div>
      )}
      <ErrorBox error={error} />
      <Field label={t("auth.mfa_code")}>
        <input name="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9 ]{6,7}" required />
      </Field>
      <button className="btn btn-primary">{t("auth.verify")}</button>
    </form>
  );
}

export function Register() {
  const { t, i18n } = useTranslation();
  const [error, setError] = useState(null);
  const [done, setDone] = useState(false);

  async function submit(e) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setError(null);
    try {
      await post("/auth/register", {
        email: f.get("email"),
        password: f.get("password"),
        first_name: f.get("first_name"),
        last_name: f.get("last_name"),
        language: i18n.language,
        accept_privacy: f.get("accept_privacy") === "on",
        marketing_opt_in: f.get("marketing") === "on",
      });
      setDone(true);
    } catch (err) {
      setError(err);
    }
  }
  if (done) return <Notice>{t("auth.check_email")}</Notice>;
  const problems = error?.body?.problems || [];
  return (
    <form className="form narrow" onSubmit={submit}>
      <h1>{t("auth.register_title")}</h1>
      <ErrorBox error={error} />
      {problems.length > 0 && (
        <ul className="alert alert-error">
          {problems.map((p) => (
            <li key={p}>{t(`password.${p}`)}</li>
          ))}
        </ul>
      )}
      <div className="row">
        <Field label={t("auth.first_name")}>
          <input name="first_name" autoComplete="given-name" required maxLength={100} />
        </Field>
        <Field label={t("auth.last_name")}>
          <input name="last_name" autoComplete="family-name" required maxLength={100} />
        </Field>
      </div>
      <Field label={t("auth.email")}>
        <input name="email" type="email" autoComplete="email" required />
      </Field>
      <Field label={t("auth.password")} hint={t("auth.password_hint")}>
        <input name="password" type="password" autoComplete="new-password" minLength={12} required />
      </Field>
      <label className="check">
        <input type="checkbox" name="accept_privacy" required />
        <span>
          {t("auth.accept_privacy")} <Link to="/privacy">{t("footer.privacy")}</Link>
        </span>
      </label>
      <label className="check">
        <input type="checkbox" name="marketing" />
        <span>{t("auth.marketing")}</span>
      </label>
      <button className="btn btn-primary">{t("auth.create_account")}</button>
    </form>
  );
}

export function VerifyEmail() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const [state, setState] = useState("pending");
  useEffect(() => {
    post("/auth/verify-email", { token: params.get("token") || "" })
      .then(() => setState("ok"))
      .catch(() => setState("error"));
  }, [params]);
  if (state === "pending") return <p>{t("common.loading")}</p>;
  return state === "ok" ? (
    <Notice>
      {t("auth.email_verified")} <Link to="/login">{t("auth.login")}</Link>
    </Notice>
  ) : (
    <ErrorBox error={{ code: "token_invalid" }} />
  );
}

export function ForgotPassword() {
  const { t } = useTranslation();
  const [sent, setSent] = useState(false);
  async function submit(e) {
    e.preventDefault();
    await post("/auth/password/forgot", { email: new FormData(e.currentTarget).get("email") }).catch(
      () => {},
    );
    setSent(true); // même message dans tous les cas (aucune énumération)
  }
  return (
    <form className="form narrow" onSubmit={submit}>
      <h1>{t("auth.forgot")}</h1>
      <Notice>{sent && t("auth.reset_sent")}</Notice>
      <Field label={t("auth.email")}>
        <input name="email" type="email" required />
      </Field>
      <button className="btn btn-primary">{t("auth.send_link")}</button>
    </form>
  );
}

export function ResetPassword() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const [error, setError] = useState(null);
  const [done, setDone] = useState(false);
  async function submit(e) {
    e.preventDefault();
    try {
      await post("/auth/password/reset", {
        token: params.get("token") || "",
        new_password: new FormData(e.currentTarget).get("password"),
      });
      setDone(true);
    } catch (err) {
      setError(err);
    }
  }
  if (done)
    return (
      <Notice>
        {t("auth.password_changed")} <Link to="/login">{t("auth.login")}</Link>
      </Notice>
    );
  return (
    <form className="form narrow" onSubmit={submit}>
      <h1>{t("auth.new_password")}</h1>
      <ErrorBox error={error} />
      <Field label={t("auth.password")} hint={t("auth.password_hint")}>
        <input name="password" type="password" autoComplete="new-password" minLength={12} required />
      </Field>
      <button className="btn btn-primary">{t("auth.save")}</button>
    </form>
  );
}
