import { useState } from "react";
import { useParams, Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { get, post } from "../api/client";
import { useAuth } from "../api/AuthContext";
import { addToGuestCart } from "../hooks/guestCart";
import { money, pname } from "../hooks/format";
import ProductCard from "../components/ProductCard";
import { ErrorBox, Notice, Spinner, StockBadge } from "../components/ui";

export default function Product() {
  const { id } = useParams();
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const { user } = useAuth();
  const qc = useQueryClient();
  const [qty, setQty] = useState(1);
  const [added, setAdded] = useState(false);
  const product = useQuery({ queryKey: ["product", id], queryFn: () => get(`/products/${id}`) });
  const also = useQuery({ queryKey: ["also", id], queryFn: () => get(`/products/${id}/also-bought`) });
  const reviews = useQuery({ queryKey: ["reviews", id], queryFn: () => get(`/products/${id}/reviews`) });
  const add = useMutation({
    mutationFn: async () => {
      if (user?.role === "client") return post("/cart/items", { product_id: Number(id), quantity: qty });
      addToGuestCart(Number(id), qty);
      return null;
    },
    onSuccess: () => {
      setAdded(true);
      qc.invalidateQueries({ queryKey: ["cart"] });
    },
  });

  if (product.isLoading) return <Spinner />;
  if (product.error) return <ErrorBox error={product.error} />;
  const p = product.data;
  const img = p.images?.[0];
  return (
    <article className="product-page">
      <nav className="breadcrumb small" aria-label={t("product.breadcrumb")}>
        <Link to="/catalog">{t("nav.catalog")}</Link> ›{" "}
        <Link to={`/catalog?category=${p.category.id}`}>
          {lang === "en" ? p.category.name_en : p.category.name_fr}
        </Link>
      </nav>
      <div className="product-layout">
        <div className="product-img large">
          {img && <img src={img.url} alt={lang === "en" ? img.alt_en : img.alt_fr} />}
        </div>
        <div>
          <h1>{pname(p, lang)}</h1>
          <p className="muted">
            {p.brand} · SKU {p.sku}
          </p>
          <p className="price big">{money(p.price_cents, lang)}</p>
          <p>{lang === "en" ? p.description_en : p.description_fr}</p>
          <h2 className="h3">{t("product.availability")}</h2>
          <ul className="availability">
            {p.availability.map((a) => (
              <li key={a.store_id}>
                <span>{a.store_name}</span> <StockBadge status={a.status} />
              </li>
            ))}
          </ul>
          <div className="row">
            <label className="row">
              <span>{t("product.quantity")}</span>
              <input
                type="number"
                min="1"
                max="20"
                value={qty}
                className="qty"
                onChange={(e) => setQty(Math.max(1, Math.min(20, Number(e.target.value) || 1)))}
              />
            </label>
            <button
              className="btn btn-primary"
              onClick={() => add.mutate()}
              disabled={add.isPending || (user && user.role !== "client")}
            >
              {t("product.add_to_cart")}
            </button>
          </div>
          <p className="small muted">{t("product.max_qty")}</p>
          <ErrorBox error={add.error} />
          <Notice>
            {added && (
              <>
                {t("product.added")} <Link to="/cart">{t("nav.cart")}</Link>
              </>
            )}
          </Notice>
          {Object.keys(p.specs || {}).length > 0 && (
            <>
              <h2 className="h3">{t("product.specs")}</h2>
              <table className="specs">
                <tbody>
                  {Object.entries(p.specs).map(([k, v]) => (
                    <tr key={k}>
                      <th scope="row">{k.replaceAll("_", " ")}</th>
                      <td>{Array.isArray(v) ? v.join(", ") : String(v)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </div>
      </div>
      {also.data?.length > 0 && (
        <section>
          <h2>{t("product.also_bought")}</h2>
          <div className="grid">
            {also.data.map((x) => (
              <ProductCard key={x.id} product={x} />
            ))}
          </div>
        </section>
      )}
      <section>
        <h2>{t("product.reviews")}</h2>
        {reviews.data?.length ? (
          <ul className="reviews">
            {reviews.data.map((r) => (
              // Texte affiché comme texte : React échappe le HTML (A-CAT-05, XSS)
              <li key={r.id}>
                <strong aria-label={t("product.rating", { n: r.rating })}>{"★".repeat(r.rating)}</strong>{" "}
                {r.comment}
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">{t("product.no_reviews")}</p>
        )}
      </section>
    </article>
  );
}
