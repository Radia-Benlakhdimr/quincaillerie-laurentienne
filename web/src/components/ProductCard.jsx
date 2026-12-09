import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { money, pname } from "../hooks/format";

export default function ProductCard({ product }) {
  const { i18n } = useTranslation();
  const lang = i18n.language;
  const img = product.images?.[0];
  return (
    <article className="card product-card">
      <Link to={`/products/${product.id}`} className="product-link">
        <div className="product-img">
          {img ? <img src={img.url} alt={lang === "en" ? img.alt_en : img.alt_fr} loading="lazy" /> : null}
        </div>
        <h3>{pname(product, lang)}</h3>
      </Link>
      <p className="muted small">
        {product.brand} · {product.sku}
      </p>
      <p className="price">{money(product.price_cents, lang)}</p>
    </article>
  );
}
