import { useTranslation } from "react-i18next";

export function Spinner() {
  const { t } = useTranslation();
  return (
    <div className="spinner" role="status" aria-live="polite">
      <span className="sr-only">{t("common.loading")}</span>
    </div>
  );
}

/** Affiche une erreur d'API traduite à partir de son code (aucun détail technique). */
export function ErrorBox({ error }) {
  const { t } = useTranslation();
  if (!error) return null;
  const code = error.code || "generic";
  const text = t(`errors.${code}`, { defaultValue: t("errors.generic") });
  return (
    <div className="alert alert-error" role="alert">
      {text}
    </div>
  );
}

export function Notice({ children, kind = "success" }) {
  if (!children) return null;
  return (
    <div className={`alert alert-${kind}`} role="status">
      {children}
    </div>
  );
}

export function Pagination({ page, total, size, onChange }) {
  const { t } = useTranslation();
  const pages = Math.max(1, Math.ceil(total / size));
  if (pages <= 1) return null;
  return (
    <nav className="pagination" aria-label={t("common.pagination")}>
      <button className="btn" disabled={page <= 1} onClick={() => onChange(page - 1)}>
        {t("common.previous")}
      </button>
      <span>{t("common.page_of", { page, pages })}</span>
      <button className="btn" disabled={page >= pages} onClick={() => onChange(page + 1)}>
        {t("common.next")}
      </button>
    </nav>
  );
}

export function StockBadge({ status }) {
  const { t } = useTranslation();
  return <span className={`badge badge-${status}`}>{t(`stock.${status}`)}</span>;
}

export function StatusBadge({ status }) {
  const { t } = useTranslation();
  return <span className={`badge status-${status}`}>{t(`status.${status}`)}</span>;
}

export function Field({ label, error, children, hint }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
      {error && (
        <span className="field-error" role="alert">
          {error}
        </span>
      )}
    </label>
  );
}
