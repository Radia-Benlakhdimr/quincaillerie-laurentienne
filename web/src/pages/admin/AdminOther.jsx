import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { api, get, patch, post, qs } from "../../api/client";
import { dateTime } from "../../hooks/format";
import { ErrorBox, Field, Notice, Pagination, Spinner } from "../../components/ui";

// ---------------------------------------------------------------- Utilisateurs (A-ADM-02)
export function AdminUsers() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [role, setRole] = useState("");
  const [page, setPage] = useState(1);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState("");
  const stores = useQuery({ queryKey: ["stores"], queryFn: () => get("/stores") });
  const users = useQuery({
    queryKey: ["admin-users", role, page],
    queryFn: () => get(`/admin/users${qs({ role, page, size: 50 })}`),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin-users"] });
  const storeName = (id) => stores.data?.find((s) => s.id === id)?.code || id;

  async function create(e) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setError(null);
    try {
      await post("/admin/users", {
        email: f.get("email"),
        first_name: f.get("first_name"),
        last_name: f.get("last_name"),
        role: f.get("role"),
        store_ids: f.getAll("stores").map(Number),
        temporary_password: f.get("password"),
      });
      e.currentTarget.reset();
      setNotice(t("admin.user_created"));
      refresh();
    } catch (err) {
      setError(err);
    }
  }
  async function toggle(u) {
    try {
      await patch(`/admin/users/${u.id}`, { is_active: !u.is_active });
      refresh();
    } catch (err) {
      setError(err);
    }
  }
  return (
    <section>
      <h1>{t("admin.users")}</h1>
      <ErrorBox error={error} />
      <Notice>{notice}</Notice>
      <form className="form card" onSubmit={create}>
        <h2 className="h3">{t("admin.new_staff")}</h2>
        <div className="row">
          <Field label={t("auth.first_name")}>
            <input name="first_name" required />
          </Field>
          <Field label={t("auth.last_name")}>
            <input name="last_name" required />
          </Field>
          <Field label={t("auth.email")}>
            <input name="email" type="email" required />
          </Field>
        </div>
        <div className="row">
          <Field label={t("admin.role")}>
            <select name="role">
              <option value="clerk">{t("roles.clerk")}</option>
              <option value="manager">{t("roles.manager")}</option>
              <option value="admin">{t("roles.admin")}</option>
            </select>
          </Field>
          <fieldset className="field">
            <legend className="field-label">{t("admin.stores")}</legend>
            {stores.data?.map((s) => (
              <label key={s.id} className="check">
                <input type="checkbox" name="stores" value={s.id} />
                <span>{s.name}</span>
              </label>
            ))}
          </fieldset>
          <Field label={t("admin.temp_password")} hint={t("auth.password_hint")}>
            <input name="password" type="password" minLength={12} required autoComplete="new-password" />
          </Field>
        </div>
        <button className="btn btn-primary">{t("admin.create")}</button>
      </form>
      <label className="row">
        <span>{t("admin.role")}</span>
        <select
          value={role}
          onChange={(e) => {
            setRole(e.target.value);
            setPage(1);
          }}
        >
          <option value="">{t("catalog.all")}</option>
          {["client", "clerk", "manager", "admin"].map((r) => (
            <option key={r} value={r}>
              {t(`roles.${r}`)}
            </option>
          ))}
        </select>
      </label>
      {users.isLoading ? (
        <Spinner />
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th scope="col">{t("auth.email")}</th>
              <th scope="col">{t("admin.name")}</th>
              <th scope="col">{t("admin.role")}</th>
              <th scope="col">{t("admin.stores")}</th>
              <th scope="col">MFA</th>
              <th scope="col">{t("admin.active")}</th>
            </tr>
          </thead>
          <tbody>
            {users.data?.items.map((u) => (
              <tr key={u.id}>
                <td>{u.email}</td>
                <td>
                  {u.first_name} {u.last_name}
                </td>
                <td>{t(`roles.${u.role}`)}</td>
                <td>{u.store_ids.map(storeName).join(", ")}</td>
                <td>{u.role !== "client" ? (u.mfa_enabled ? "✔" : "—") : ""}</td>
                <td>
                  <button className="btn-link" onClick={() => toggle(u)}>
                    {u.is_active ? t("admin.deactivate") : t("admin.reactivate")}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Pagination page={page} total={users.data?.total || 0} size={50} onChange={setPage} />
    </section>
  );
}

// ---------------------------------------------------------------- Promotions (A-ORD-10)
export function AdminPromotions() {
  const { t, i18n } = useTranslation();
  const qc = useQueryClient();
  const [error, setError] = useState(null);
  const promos = useQuery({ queryKey: ["admin-promos"], queryFn: () => get("/admin/promotions") });
  const cats = useQuery({ queryKey: ["categories"], queryFn: () => get("/categories") });
  const toggle = useMutation({
    mutationFn: (p) => api(`/admin/promotions/${p.id}/active?active=${!p.is_active}`, { method: "PATCH" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-promos"] }),
  });
  async function create(e) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const type = f.get("type");
    const raw = Number(f.get("value"));
    const scope = f.get("scope");
    setError(null);
    try {
      await post("/admin/promotions", {
        name: f.get("name"),
        type,
        value: type === "percent" ? Math.round(raw * 100) : Math.round(raw * 100),
        scope,
        category_id: scope === "category" ? Number(f.get("category_id")) : null,
        product_id: scope === "product" ? Number(f.get("product_id")) : null,
        starts_at: new Date(f.get("starts_at")).toISOString(),
        ends_at: new Date(f.get("ends_at")).toISOString(),
        code: f.get("code") || null,
        max_uses: f.get("max_uses") ? Number(f.get("max_uses")) : null,
      });
      e.currentTarget.reset();
      qc.invalidateQueries({ queryKey: ["admin-promos"] });
    } catch (err) {
      setError(err);
    }
  }
  return (
    <section>
      <h1>{t("admin.promotions")}</h1>
      <ErrorBox error={error} />
      <form className="form card" onSubmit={create}>
        <div className="row">
          <Field label={t("admin.name")}>
            <input name="name" required />
          </Field>
          <Field label={t("admin.promo_type")}>
            <select name="type">
              <option value="percent">%</option>
              <option value="fixed">$</option>
            </select>
          </Field>
          <Field label={t("admin.promo_value")} hint={t("admin.promo_value_hint")}>
            <input name="value" type="number" step="0.01" min="0.01" required />
          </Field>
        </div>
        <div className="row">
          <Field label={t("admin.promo_scope")}>
            <select name="scope">
              <option value="category">{t("admin.scope_category")}</option>
              <option value="product">{t("admin.scope_product")}</option>
              <option value="order">{t("admin.scope_order")}</option>
            </select>
          </Field>
          <Field label={t("catalog.categories")}>
            <select name="category_id">
              {cats.data
                ?.flatMap((c) => [c, ...(c.children || [])])
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {i18n.language === "en" ? c.name_en : c.name_fr}
                  </option>
                ))}
            </select>
          </Field>
          <Field label={t("admin.product_id")}>
            <input name="product_id" type="number" min="1" />
          </Field>
        </div>
        <div className="row">
          <Field label={t("admin.starts")}>
            <input name="starts_at" type="datetime-local" required />
          </Field>
          <Field label={t("admin.ends")}>
            <input name="ends_at" type="datetime-local" required />
          </Field>
          <Field label={t("admin.code")}>
            <input name="code" pattern="[A-Za-z0-9_-]{3,40}" />
          </Field>
          <Field label={t("admin.max_uses")}>
            <input name="max_uses" type="number" min="1" />
          </Field>
        </div>
        <button className="btn btn-primary">{t("admin.create")}</button>
      </form>
      <table className="table">
        <thead>
          <tr>
            <th scope="col">{t("admin.name")}</th>
            <th scope="col">{t("admin.promo_value")}</th>
            <th scope="col">{t("admin.promo_scope")}</th>
            <th scope="col">{t("admin.code")}</th>
            <th scope="col">{t("admin.period")}</th>
            <th scope="col">{t("admin.active")}</th>
          </tr>
        </thead>
        <tbody>
          {promos.data?.map((p) => (
            <tr key={p.id}>
              <td>{p.name}</td>
              <td>{p.type === "percent" ? `${p.value / 100} %` : `${(p.value / 100).toFixed(2)} $`}</td>
              <td>{t(`admin.scope_${p.scope}`)}</td>
              <td>{p.code ? `${p.code} (${p.used_count}/${p.max_uses})` : "—"}</td>
              <td className="small">
                {dateTime(p.starts_at, i18n.language)} → {dateTime(p.ends_at, i18n.language)}
              </td>
              <td>
                <button className="btn-link" onClick={() => toggle.mutate(p)}>
                  {p.is_active ? t("admin.deactivate") : t("admin.reactivate")}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

// ---------------------------------------------------------------- Journal d'audit (A-ADM-04)
export function AdminAudit() {
  const { t, i18n } = useTranslation();
  const [filters, setFilters] = useState({ action: "", entity: "", start: "", end: "" });
  const [page, setPage] = useState(1);
  const logs = useQuery({
    queryKey: ["audit", filters, page],
    queryFn: () => get(`/admin/audit${qs({ ...filters, page, size: 50 })}`),
  });
  const set = (k) => (e) => {
    setFilters({ ...filters, [k]: e.target.value });
    setPage(1);
  };
  return (
    <section>
      <h1>{t("admin.audit")}</h1>
      <div className="row">
        <Field label={t("admin.action")}>
          <select value={filters.action} onChange={set("action")}>
            <option value="">{t("catalog.all")}</option>
            {["product", "user", "inventory", "order", "promotion", "privacy", "kb"].map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t("admin.from")}>
          <input type="date" value={filters.start} onChange={set("start")} />
        </Field>
        <Field label={t("admin.to")}>
          <input type="date" value={filters.end} onChange={set("end")} />
        </Field>
      </div>
      <ErrorBox error={logs.error} />
      <table className="table small">
        <thead>
          <tr>
            <th scope="col">{t("orders.date")}</th>
            <th scope="col">{t("admin.action")}</th>
            <th scope="col">{t("admin.entity")}</th>
            <th scope="col">{t("admin.before")}</th>
            <th scope="col">{t("admin.after")}</th>
            <th scope="col">{t("admin.actor")}</th>
          </tr>
        </thead>
        <tbody>
          {logs.data?.items.map((l) => (
            <tr key={l.id}>
              <td>{dateTime(l.created_at, i18n.language)}</td>
              <td>{l.action}</td>
              <td>
                {l.entity} {l.entity_id}
              </td>
              <td>
                <code>{l.before ? JSON.stringify(l.before) : ""}</code>
              </td>
              <td>
                <code>{l.after ? JSON.stringify(l.after) : ""}</code>
              </td>
              <td className="muted">{l.actor_id?.slice(0, 8)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <Pagination page={page} total={logs.data?.total || 0} size={50} onChange={setPage} />
    </section>
  );
}

// ---------------------------------------------------------------- Base de connaissances (A-ADM-05)
export function AdminKb() {
  const { t, i18n } = useTranslation();
  const qc = useQueryClient();
  const [notice, setNotice] = useState("");
  const [error, setError] = useState(null);
  const kb = useQuery({ queryKey: ["kb"], queryFn: () => get("/admin/kb") });
  const reindex = useMutation({
    mutationFn: () => post("/admin/kb/reindex?force=false"),
    onSuccess: (r) => {
      setNotice(JSON.stringify(r));
      qc.invalidateQueries({ queryKey: ["kb"] });
    },
    onError: setError,
  });
  async function upload(e) {
    e.preventDefault();
    const form = new FormData();
    form.append("file", e.currentTarget.file.files[0]);
    try {
      const r = await api("/admin/kb/documents", { method: "POST", form });
      setNotice(`${r.file} : ${r.result}`);
      qc.invalidateQueries({ queryKey: ["kb"] });
    } catch (err) {
      setError(err);
    }
  }
  if (kb.isLoading) return <Spinner />;
  const d = kb.data;
  return (
    <section>
      <h1>{t("admin.kb")}</h1>
      <ErrorBox error={error || kb.error} />
      <Notice>{notice}</Notice>
      <div className="kpis">
        <div className="card kpi">
          <span>{t("admin.kb_docs")}</span>
          <strong>{d.documents.length}</strong>
        </div>
        <div className="card kpi">
          <span>{t("admin.kb_answers")}</span>
          <strong>{d.answers}</strong>
        </div>
        <div className="card kpi">
          <span>{t("admin.kb_refusals")}</span>
          <strong>{d.refusals}</strong>
        </div>
        <div className="card kpi">
          <span>👍 / 👎</span>
          <strong>
            {d.feedback.helpful} / {d.feedback.not_helpful}
          </strong>
        </div>
      </div>
      <div className="row">
        <button className="btn" onClick={() => reindex.mutate()} disabled={reindex.isPending}>
          {t("admin.kb_reindex")}
        </button>
        <form onSubmit={upload} className="row">
          <label className="sr-only" htmlFor="kbfile">
            {t("admin.kb_upload")}
          </label>
          <input id="kbfile" name="file" type="file" accept=".md" required />
          <button className="btn btn-primary">{t("admin.kb_upload")}</button>
        </form>
      </div>
      <p className="small muted">{t("admin.kb_rule")}</p>
      <table className="table small">
        <thead>
          <tr>
            <th scope="col">{t("admin.kb_title")}</th>
            <th scope="col">{t("account.language")}</th>
            <th scope="col">{t("admin.kb_category")}</th>
            <th scope="col">Version</th>
            <th scope="col">{t("admin.kb_updated")}</th>
          </tr>
        </thead>
        <tbody>
          {d.documents.map((doc) => (
            <tr key={doc.slug}>
              <td>{doc.title}</td>
              <td>{doc.language}</td>
              <td>{doc.category}</td>
              <td>{doc.version}</td>
              <td>{dateTime(doc.updated_at, i18n.language)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

// ---------------------------------------------------------------- Modération des avis (A-CAT-05)
export function AdminReviews() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const reviews = useQuery({ queryKey: ["admin-reviews"], queryFn: () => get("/admin/reviews") });
  const decide = useMutation({
    mutationFn: ({ id, decision }) => post(`/admin/reviews/${id}/${decision}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-reviews"] }),
  });
  return (
    <section>
      <h1>{t("admin.reviews")}</h1>
      {reviews.data?.length === 0 && <p>{t("admin.no_reviews")}</p>}
      <ul className="lines">
        {reviews.data?.map((r) => (
          <li key={r.id} className="card">
            <strong>{"★".repeat(r.rating)}</strong> — {t("admin.product_id")} {r.product_id}
            {/* Le commentaire est affiché comme TEXTE : un <script> reste du texte (XSS) */}
            <p>{r.comment}</p>
            <button
              className="btn btn-primary"
              onClick={() => decide.mutate({ id: r.id, decision: "approve" })}
            >
              {t("admin.approve")}
            </button>
            <button className="btn" onClick={() => decide.mutate({ id: r.id, decision: "reject" })}>
              {t("admin.reject")}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
