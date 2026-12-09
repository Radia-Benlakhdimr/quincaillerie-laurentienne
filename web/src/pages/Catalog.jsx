import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { get, qs } from "../api/client";
import ProductCard from "../components/ProductCard";
import { ErrorBox, Pagination, Spinner } from "../components/ui";

function CategoryTree({ nodes, current, onSelect, lang, depth = 0 }) {
  return (
    <ul className={depth ? "tree-sub" : "tree"}>
      {nodes.map((c) => (
        <li key={c.id}>
          <button
            className={`btn-link ${String(c.id) === current ? "active" : ""}`}
            aria-current={String(c.id) === current ? "true" : undefined}
            onClick={() => onSelect(c.id)}
          >
            {lang === "en" ? c.name_en : c.name_fr}
          </button>
          {c.children?.length > 0 && (
            <CategoryTree
              nodes={c.children}
              current={current}
              onSelect={onSelect}
              lang={lang}
              depth={depth + 1}
            />
          )}
        </li>
      ))}
    </ul>
  );
}

/** Catalogue + résultats de recherche (A-CAT-01, 03, 04). L'état vit dans l'URL (partageable). */
export default function Catalog({ searchMode = false }) {
  const { t, i18n } = useTranslation();
  const [params, setParams] = useSearchParams();
  const page = Number(params.get("page") || 1);
  const filters = {
    q: params.get("q") || "",
    category_id: params.get("category") || "",
    brand: params.get("brand") || "",
    min_price: params.get("min") ? Math.round(Number(params.get("min")) * 100) : "",
    max_price: params.get("max") ? Math.round(Number(params.get("max")) * 100) : "",
    store_id: params.get("store") || "",
    in_stock: params.get("store") ? "true" : "",
    sort: params.get("sort") || "relevance",
  };
  const set = (key, value) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    next.delete("page");
    setParams(next);
  };
  const cats = useQuery({ queryKey: ["categories"], queryFn: () => get("/categories") });
  const brands = useQuery({ queryKey: ["brands"], queryFn: () => get("/brands") });
  const stores = useQuery({ queryKey: ["stores"], queryFn: () => get("/stores") });
  const list = useQuery({
    queryKey: ["products", filters, page],
    queryFn: () => get(`/products${qs({ ...filters, page, size: 24 })}`),
    placeholderData: (prev) => prev,
  });

  return (
    <div className="catalog">
      <aside className="filters" aria-label={t("catalog.filters")}>
        <h2 className="h3">{t("catalog.categories")}</h2>
        <button className="btn-link" onClick={() => set("category", "")}>
          {t("catalog.all")}
        </button>
        {cats.data && (
          <CategoryTree
            nodes={cats.data}
            current={filters.category_id}
            onSelect={(id) => set("category", id)}
            lang={i18n.language}
          />
        )}
        <label className="field">
          <span className="field-label">{t("catalog.brand")}</span>
          <select value={filters.brand} onChange={(e) => set("brand", e.target.value)}>
            <option value="">{t("catalog.all")}</option>
            {brands.data?.map((b) => (
              <option key={b}>{b}</option>
            ))}
          </select>
        </label>
        <fieldset className="field">
          <legend className="field-label">{t("catalog.price")}</legend>
          <div className="row">
            <input
              type="number"
              min="0"
              aria-label={t("catalog.min")}
              placeholder={t("catalog.min")}
              defaultValue={params.get("min") || ""}
              onBlur={(e) => set("min", e.target.value)}
            />
            <input
              type="number"
              min="0"
              aria-label={t("catalog.max")}
              placeholder={t("catalog.max")}
              defaultValue={params.get("max") || ""}
              onBlur={(e) => set("max", e.target.value)}
            />
          </div>
        </fieldset>
        <label className="field">
          <span className="field-label">{t("catalog.available_in")}</span>
          <select value={filters.store_id} onChange={(e) => set("store", e.target.value)}>
            <option value="">{t("catalog.any_store")}</option>
            {stores.data?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
      </aside>
      <section>
        <div className="row between">
          <h1>{searchMode ? t("catalog.results_for", { q: filters.q }) : t("catalog.title")}</h1>
          <label className="row">
            <span>{t("catalog.sort")}</span>
            <select value={filters.sort} onChange={(e) => set("sort", e.target.value)}>
              <option value="relevance">{t("catalog.sort_relevance")}</option>
              <option value="price_asc">{t("catalog.sort_price_asc")}</option>
              <option value="price_desc">{t("catalog.sort_price_desc")}</option>
              <option value={i18n.language === "en" ? "name_en" : "name"}>{t("catalog.sort_name")}</option>
              <option value="newest">{t("catalog.sort_newest")}</option>
            </select>
          </label>
        </div>
        <ErrorBox error={list.error} />
        {list.isLoading ? (
          <Spinner />
        ) : list.data?.total === 0 ? (
          <p>{t("catalog.empty")}</p>
        ) : (
          <>
            <p className="muted">{t("catalog.count", { count: list.data?.total || 0 })}</p>
            <div className="grid">
              {list.data?.items.map((p) => (
                <ProductCard key={p.id} product={p} />
              ))}
            </div>
            <Pagination
              page={page}
              total={list.data?.total || 0}
              size={24}
              onChange={(p) => set("page", p)}
            />
          </>
        )}
      </section>
    </div>
  );
}
