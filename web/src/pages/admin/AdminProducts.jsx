import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { api, del, get, patch, post } from "../../api/client";
import { money } from "../../hooks/format";
import { ErrorBox, Field, Notice, Pagination, Spinner } from "../../components/ui";

function flatten(nodes, depth = 0) {
  return nodes.flatMap((n) => [{ ...n, depth }, ...flatten(n.children || [], depth + 1)]);
}

function ProductForm({ product, categories, onDone }) {
  const { t } = useTranslation();
  const [error, setError] = useState(null);
  async function submit(e) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const body = {
      name_fr: f.get("name_fr"),
      name_en: f.get("name_en"),
      brand: f.get("brand"),
      description_fr: f.get("description_fr"),
      description_en: f.get("description_en"),
      category_id: Number(f.get("category_id")),
      price_cents: Math.round(Number(f.get("price")) * 100),
      is_active: f.get("is_active") === "on",
    };
    try {
      let saved = product
        ? await patch(`/admin/products/${product.id}`, body)
        : await post("/admin/products", { ...body, sku: f.get("sku").toUpperCase() });
      const file = f.get("image");
      if (file && file.size) {
        const form = new FormData();
        form.append("file", file);
        saved = await api(`/admin/products/${saved.id}/images`, { method: "POST", form });
      }
      onDone(saved);
    } catch (err) {
      setError(err);
    }
  }
  return (
    <form className="form card" onSubmit={submit}>
      <h2 className="h3">{product ? `${t("admin.edit")} ${product.sku}` : t("admin.new_product")}</h2>
      <ErrorBox error={error} />
      {!product && (
        <Field label="SKU">
          <input name="sku" required pattern="[A-Za-z0-9-]{3,40}" />
        </Field>
      )}
      <div className="row">
        <Field label={t("admin.name_fr")}>
          <input name="name_fr" defaultValue={product?.name_fr} required />
        </Field>
        <Field label={t("admin.name_en")}>
          <input name="name_en" defaultValue={product?.name_en} required />
        </Field>
      </div>
      <div className="row">
        <Field label={t("catalog.brand")}>
          <input name="brand" defaultValue={product?.brand} required />
        </Field>
        <Field label={t("admin.price")}>
          <input
            name="price"
            type="number"
            step="0.01"
            min="0"
            defaultValue={product ? product.price_cents / 100 : ""}
            required
          />
        </Field>
        <Field label={t("catalog.categories")}>
          <select name="category_id" defaultValue={product?.category_id} required>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {"— ".repeat(c.depth)}
                {c.name_fr}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <Field label={t("admin.desc_fr")}>
        <textarea name="description_fr" rows={3} defaultValue={product?.description_fr} />
      </Field>
      <Field label={t("admin.desc_en")}>
        <textarea name="description_en" rows={3} defaultValue={product?.description_en} />
      </Field>
      <Field label={t("admin.image")} hint={t("admin.image_hint")}>
        <input name="image" type="file" accept="image/png,image/jpeg,image/webp" />
      </Field>
      <label className="check">
        <input type="checkbox" name="is_active" defaultChecked={product ? product.is_active : true} />
        <span>{t("admin.active")}</span>
      </label>
      <div className="row">
        <button className="btn btn-primary">{t("auth.save")}</button>
        <button type="button" className="btn" onClick={() => onDone(null)}>
          {t("common.cancel")}
        </button>
      </div>
    </form>
  );
}

export default function AdminProducts() {
  const { t, i18n } = useTranslation();
  const qc = useQueryClient();
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [editing, setEditing] = useState(undefined);
  const [notice, setNotice] = useState("");
  const list = useQuery({
    queryKey: ["admin-products", page, q],
    queryFn: () => get(`/admin/products?page=${page}&size=50${q ? `&q=${encodeURIComponent(q)}` : ""}`),
  });
  const cats = useQuery({ queryKey: ["categories"], queryFn: () => get("/categories") });
  const deactivate = useMutation({
    mutationFn: (id) => del(`/admin/products/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-products"] }),
  });
  const loadFull = async (id) =>
    setEditing(await get(`/products/${id}`).catch(() => list.data.items.find((p) => p.id === id)));

  return (
    <section>
      <div className="row between">
        <h1>{t("admin.products")}</h1>
        <button className="btn btn-primary" onClick={() => setEditing(null)}>
          {t("admin.new_product")}
        </button>
      </div>
      <Notice>{notice}</Notice>
      {editing !== undefined && cats.data && (
        <ProductForm
          product={editing}
          categories={flatten(cats.data)}
          onDone={(saved) => {
            setEditing(undefined);
            if (saved) setNotice(t("account.saved"));
            qc.invalidateQueries({ queryKey: ["admin-products"] });
          }}
        />
      )}
      <input
        type="search"
        placeholder={t("nav.search_placeholder")}
        aria-label={t("nav.search")}
        value={q}
        onChange={(e) => {
          setQ(e.target.value);
          setPage(1);
        }}
      />
      {list.isLoading ? (
        <Spinner />
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th scope="col">SKU</th>
              <th scope="col">{t("cart.product")}</th>
              <th scope="col">{t("catalog.brand")}</th>
              <th scope="col">{t("admin.price")}</th>
              <th scope="col">{t("admin.active")}</th>
              <th scope="col">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {list.data?.items.map((p) => (
              <tr key={p.id}>
                <td>{p.sku}</td>
                <td>{i18n.language === "en" ? p.name_en : p.name_fr}</td>
                <td>{p.brand}</td>
                <td>{money(p.price_cents, i18n.language)}</td>
                <td>{p.is_active ? "✔" : "—"}</td>
                <td className="actions">
                  <button className="btn-link" onClick={() => loadFull(p.id)}>
                    {t("admin.edit")}
                  </button>
                  {p.is_active && (
                    <button
                      className="btn-link"
                      onClick={() => window.confirm(t("admin.deactivate_confirm")) && deactivate.mutate(p.id)}
                    >
                      {t("admin.deactivate")}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Pagination page={page} total={list.data?.total || 0} size={50} onChange={setPage} />
    </section>
  );
}
