import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { get } from "../../api/client";
import { money } from "../../hooks/format";
import { ErrorBox, Spinner } from "../../components/ui";

/** A-ADM-03 : ventes par jour et par magasin, 10 meilleurs produits, panier moyen, stock faible, statuts. */
export default function AdminDashboard() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const summary = useQuery({ queryKey: ["rep-sum"], queryFn: () => get("/admin/reports/summary") });
  const sales = useQuery({ queryKey: ["rep-sales"], queryFn: () => get("/admin/reports/sales-by-day") });
  const top = useQuery({ queryKey: ["rep-top"], queryFn: () => get("/admin/reports/top-products") });
  if (summary.isLoading) return <Spinner />;
  const s = summary.data;
  const stores = [...new Set((sales.data || []).map((r) => r.store))];
  const byDay = Object.values(
    (sales.data || []).reduce((acc, r) => {
      acc[r.day] = acc[r.day] || { day: r.day.slice(5) };
      acc[r.day][r.store] = r.total_cents / 100;
      return acc;
    }, {}),
  );
  const colors = ["#14532d", "#2563eb", "#b45309"];
  return (
    <section>
      <h1>{t("admin.dashboard")}</h1>
      <ErrorBox error={summary.error} />
      <div className="kpis">
        <div className="card kpi">
          <span>{t("admin.kpi_orders")}</span>
          <strong>{s.orders}</strong>
        </div>
        <div className="card kpi">
          <span>{t("admin.kpi_revenue")}</span>
          <strong>{money(s.revenue_cents, lang)}</strong>
        </div>
        <div className="card kpi">
          <span>{t("admin.kpi_basket")}</span>
          <strong>{money(s.average_basket_cents, lang)}</strong>
        </div>
        <div className="card kpi">
          <span>{t("admin.kpi_low")}</span>
          <strong>{s.low_stock.length}</strong>
        </div>
      </div>
      <h2 className="h3">{t("admin.sales_by_day")}</h2>
      <div className="chart" role="img" aria-label={t("admin.sales_by_day")}>
        <ResponsiveContainer width="100%" height={280}>
          <BarChart data={byDay}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="day" />
            <YAxis />
            <Tooltip />
            <Legend />
            {stores.map((st, i) => (
              <Bar key={st} dataKey={st} stackId="a" fill={colors[i % 3]} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="two-cols">
        <section>
          <h2 className="h3">{t("admin.top_products")}</h2>
          <table className="table">
            <thead>
              <tr>
                <th scope="col">SKU</th>
                <th scope="col">{t("cart.product")}</th>
                <th scope="col">{t("admin.units")}</th>
              </tr>
            </thead>
            <tbody>
              {top.data?.map((p) => (
                <tr key={p.id}>
                  <td>{p.sku}</td>
                  <td>{lang === "en" ? p.name_en : p.name_fr}</td>
                  <td>{p.units}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section>
          <h2 className="h3">{t("admin.orders_by_status")}</h2>
          <ul className="lines">
            {Object.entries(s.orders_by_status).map(([k, v]) => (
              <li key={k}>
                {t(`status.${k}`)} : <strong>{v}</strong>
              </li>
            ))}
          </ul>
          <h2 className="h3">{t("admin.low_stock")}</h2>
          <ul className="lines small">
            {s.low_stock.slice(0, 15).map((r, i) => (
              <li key={i}>
                {r.sku} — {lang === "en" ? r.name_en : r.name_fr} ({r.store}) : {r.available}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </section>
  );
}
