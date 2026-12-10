import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { QRCodeSVG } from "qrcode.react";
import { get, post } from "../api/client";
import { dateTime, money } from "../hooks/format";
import { ErrorBox, Notice, Pagination, Spinner, StatusBadge } from "../components/ui";

export function Orders() {
  const { t, i18n } = useTranslation();
  const [page, setPage] = useState(1);
  const q = useQuery({ queryKey: ["orders", page], queryFn: () => get(`/orders?page=${page}&size=20`) });
  if (q.isLoading) return <Spinner />;
  return (
    <section>
      <h1>{t("orders.title")}</h1>
      <ErrorBox error={q.error} />
      {q.data?.items.length === 0 ? (
        <p>{t("orders.empty")}</p>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th scope="col">{t("orders.number")}</th>
              <th scope="col">{t("orders.date")}</th>
              <th scope="col">{t("orders.status")}</th>
              <th scope="col">{t("cart.total")}</th>
            </tr>
          </thead>
          <tbody>
            {q.data?.items.map((o) => (
              <tr key={o.id}>
                <td>
                  <Link to={`/account/orders/${o.id}`}>{o.number}</Link>
                </td>
                <td>{dateTime(o.created_at, i18n.language)}</td>
                <td>
                  <StatusBadge status={o.status} />
                </td>
                <td>{money(o.total_cents, i18n.language)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Pagination page={page} total={q.data?.total || 0} size={20} onChange={setPage} />
    </section>
  );
}

export function OrderDetail() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const qc = useQueryClient();
  const order = useQuery({
    queryKey: ["order", id],
    queryFn: () => get(`/orders/${id}`),
    // Juste après Stripe, le webhook peut arriver quelques secondes plus tard : on revérifie.
    refetchInterval: (q) => (q.state.data?.status === "pending_payment" ? 3000 : false),
  });
  const qr = useQuery({
    queryKey: ["qr", id],
    queryFn: () => get(`/orders/${id}/pickup-qr`),
    enabled: order.data?.status === "ready_for_pickup",
  });
  const cancel = useMutation({
    mutationFn: () => post(`/orders/${id}/cancel`),
    onSuccess: (data) => qc.setQueryData(["order", id], data),
  });
  if (order.isLoading) return <Spinner />;
  if (order.error) return <ErrorBox error={order.error} />;
  const o = order.data;
  return (
    <article>
      <h1>
        {t("orders.order")} {o.number} <StatusBadge status={o.status} />
      </h1>
      <Notice>{params.get("paid") && o.status !== "pending_payment" && t("orders.thanks")}</Notice>
      {o.status === "pending_payment" && (
        <div className="alert alert-warning">{t("orders.awaiting_payment")}</div>
      )}
      {o.status === "ready_for_pickup" && qr.data && (
        <section className="card pickup-qr">
          <h2 className="h3">{t("orders.pickup_code")}</h2>
          <QRCodeSVG value={qr.data.token} size={220} level="M" aria-label={t("orders.pickup_code")} />
          <p className="small">{t("orders.pickup_hint")}</p>
        </section>
      )}
      <h2 className="h3">{t("orders.items")}</h2>
      <ul className="lines">
        {o.items.map((i) => (
          <li key={i.id}>
            {i.quantity} × {i.product_name_snapshot} <span className="muted small">({i.sku_snapshot})</span> —{" "}
            {money(i.unit_price_cents * i.quantity, lang)}
          </li>
        ))}
      </ul>
      <dl className="totals-inline">
        <dt>{t("cart.subtotal")}</dt>
        <dd>{money(o.subtotal_cents, lang)}</dd>
        {o.discount_cents > 0 && (
          <>
            <dt>{t("cart.discount")}</dt>
            <dd>−{money(o.discount_cents, lang)}</dd>
          </>
        )}
        <dt>{t("cart.gst")}</dt>
        <dd>{money(o.gst_cents, lang)}</dd>
        <dt>{t("cart.qst")}</dt>
        <dd>{money(o.qst_cents, lang)}</dd>
        <dt>{t("cart.total")}</dt>
        <dd className="strong">{money(o.total_cents, lang)}</dd>
      </dl>
      <h2 className="h3">{t("orders.timeline")}</h2>
      <ol className="timeline">
        {o.history.map((h, i) => (
          <li key={i}>
            <StatusBadge status={h.to_status} />{" "}
            <span className="small muted">{dateTime(h.created_at, lang)}</span>
          </li>
        ))}
      </ol>
      <ErrorBox error={cancel.error} />
      {o.status === "paid" && (
        <button
          className="btn btn-danger"
          onClick={() => window.confirm(t("orders.cancel_confirm")) && cancel.mutate()}
        >
          {t("orders.cancel")}
        </button>
      )}
    </article>
  );
}

/** Mode démo sans clé Stripe : simule l'événement signé que Stripe enverrait. */
export function SimulatedCheckout() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const orderId = params.get("order");
  const pay = useMutation({ mutationFn: () => post(`/checkout/simulate/${orderId}`) });
  if (pay.isSuccess) {
    return (
      <Notice>
        {t("checkout.sim_done")}{" "}
        <Link to={`/account/orders/${orderId}?paid=1`}>{t("checkout.see_order")}</Link>
      </Notice>
    );
  }
  return (
    <section className="narrow card">
      <h1>{t("checkout.sim_title")}</h1>
      <p>{t("checkout.sim_text")}</p>
      <ErrorBox error={pay.error} />
      <button className="btn btn-primary" onClick={() => pay.mutate()}>
        {t("checkout.sim_pay")}
      </button>{" "}
      <Link to="/cart">{t("common.cancel")}</Link>
    </section>
  );
}
