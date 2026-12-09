import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { get } from "../api/client";
import ProductCard from "../components/ProductCard";
import { Spinner } from "../components/ui";

export default function Home() {
  const { t, i18n } = useTranslation();
  const featured = useQuery({ queryKey: ["featured"], queryFn: () => get("/products?size=8&sort=newest") });
  const cats = useQuery({ queryKey: ["categories"], queryFn: () => get("/categories") });
  return (
    <>
      <section className="hero">
        <h1>{t("home.title")}</h1>
        <p>{t("home.subtitle")}</p>
        <div className="row">
          <Link className="btn btn-primary" to="/catalog">
            {t("home.cta")}
          </Link>
          <Link className="btn" to="/stores">
            {t("nav.stores")}
          </Link>
        </div>
      </section>
      <section aria-labelledby="cat-h">
        <h2 id="cat-h">{t("home.categories")}</h2>
        <ul className="chips">
          {cats.data?.map((c) => (
            <li key={c.id}>
              <Link to={`/catalog?category=${c.id}`}>{i18n.language === "en" ? c.name_en : c.name_fr}</Link>
            </li>
          ))}
        </ul>
      </section>
      <section aria-labelledby="new-h">
        <h2 id="new-h">{t("home.featured")}</h2>
        {featured.isLoading ? (
          <Spinner />
        ) : (
          <div className="grid">
            {featured.data?.items.map((p) => (
              <ProductCard key={p.id} product={p} />
            ))}
          </div>
        )}
      </section>
      <section className="steps" aria-labelledby="how-h">
        <h2 id="how-h">{t("home.how")}</h2>
        <ol>
          <li>{t("home.step1")}</li>
          <li>{t("home.step2")}</li>
          <li>{t("home.step3")}</li>
        </ol>
      </section>
    </>
  );
}
