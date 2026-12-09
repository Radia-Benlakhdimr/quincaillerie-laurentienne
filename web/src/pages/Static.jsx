import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

export function PrivacyPolicy() {
  const { t } = useTranslation();
  const sections = t("policy.sections", { returnObjects: true });
  return (
    <article className="prose">
      <h1>{t("policy.title")}</h1>
      <p className="muted">{t("policy.version")}</p>
      {Array.isArray(sections) &&
        sections.map((s) => (
          <section key={s.h}>
            <h2 className="h3">{s.h}</h2>
            <p>{s.p}</p>
          </section>
        ))}
    </article>
  );
}

export function NotFound() {
  const { t } = useTranslation();
  return (
    <section>
      <h1>{t("notfound.title")}</h1>
      <Link to="/">{t("notfound.home")}</Link>
    </section>
  );
}
