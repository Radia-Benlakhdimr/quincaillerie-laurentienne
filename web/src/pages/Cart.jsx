import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { del, get, patch, post, put } from "../api/client";
import { useAuth } from "../api/AuthContext";
import { guestCart } from "../hooks/guestCart";
import { money, pname } from "../hooks/format";
import { ErrorBox, Spinner, StockBadge } from "../components/ui";

export default function Cart() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const { user } = useAuth();
  const qc = useQueryClient();
  const [promo, setPromo] = useState("");
  const isClient = user?.role === "client";
  const cart = useQuery({ queryKey: ["cart"], queryFn: () => get("/cart"), enabled: isClient });
  const stores = useQuery({ queryKey: ["stores"], queryFn: () => get("/stores") });
  const update = (fn) => ({ mutationFn: fn, onSuccess: (data) => qc.setQueryData(["cart"], data) });
  const setStore = useMutation(update((store_id) => put("/cart", { store_id: Number(store_id) })));
  const setQty = useMutation(update(({ id, quantity }) => patch(`/cart/items/${id}`, { quantity })));
  const remove = useMutation(update((id) => del(`/cart/items/${id}`)));
  // Le serveur calcule TOUS les montants : on n'envoie ni prix ni total (A-D2).
  const checkout = useMutation({
    mutationFn: () => post("/checkout", promo ? { promo_code: promo } : {}),
    onSuccess: (data) => {
      window.location.assign(data.checkout_url);
    },
  });

  if (!isClient) {
    const guest = guestCart();
    return (
      <section className="narrow">
        <h1>{t("cart.title")}</h1>
        <p>{guest.length ? t("cart.guest_items", { count: guest.length }) : t("cart.empty")}</p>
        <p>
          <Link className="btn btn-primary" to="/login?next=/cart">
            {t("cart.login_to_checkout")}
          </Link>
        </p>
      </section>
    );
  }
  if (cart.isLoading) return <Spinner />;
  const c = cart.data;
  const blocked = !c?.store_id || c.unavailable_product_ids.length > 0 || !c.items.length;
  return (
    <section>
      <h1>{t("cart.title")}</h1>
      <ErrorBox error={cart.error || setStore.error || setQty.error || remove.error || checkout.error} />
      {!user.email_verified && <div className="alert alert-warning">{t("cart.verify_email")}</div>}
      <label className="field narrow">
        <span className="field-label">{t("cart.pickup_store")}</span>
        <select value={c?.store_id || ""} onChange={(e) => setStore.mutate(e.target.value)}>
          <option value="" disabled>
            {t("cart.choose_store")}
          </option>
          {stores.data?.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
      </label>
      {!c?.items.length ? (
        <p>
          {t("cart.empty")} <Link to="/catalog">{t("nav.catalog")}</Link>
        </p>
      ) : (
        <table className="table cart-table">
          <thead>
            <tr>
              <th scope="col">{t("cart.product")}</th>
              <th scope="col">{t("cart.availability")}</th>
              <th scope="col">{t("cart.unit_price")}</th>
              <th scope="col">{t("cart.quantity")}</th>
              <th scope="col">{t("cart.total")}</th>
              <th scope="col">
                <span className="sr-only">{t("cart.remove")}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {c.items.map((i) => (
              <tr
                key={i.product_id}
                className={c.unavailable_product_ids.includes(i.product_id) ? "row-warning" : ""}
              >
                <td>
                  <Link to={`/products/${i.product_id}`}>{pname(i, lang)}</Link>
                  <div className="small muted">{i.sku}</div>
                </td>
                <td>
                  {i.availability_status && <StockBadge status={i.availability_status} />}
                  {i.available_in_store === false && (
                    <div className="small error-text">{t("cart.not_enough")}</div>
                  )}
                </td>
                <td>
                  {money(i.unit_price_cents, lang)}
                  {i.discount_cents > 0 && (
                    <div className="small success-text">−{money(i.discount_cents, lang)}</div>
                  )}
                </td>
                <td>
                  <input
                    type="number"
                    min="1"
                    max="20"
                    className="qty"
                    defaultValue={i.quantity}
                    aria-label={`${t("cart.quantity")} — ${pname(i, lang)}`}
                    onBlur={(e) => {
                      const q = Math.max(1, Math.min(20, Number(e.target.value) || 1));
                      if (q !== i.quantity) setQty.mutate({ id: i.product_id, quantity: q });
                    }}
                  />
                </td>
                <td>{money(i.line_total_cents - i.discount_cents, lang)}</td>
                <td>
                  <button className="btn-link" onClick={() => remove.mutate(i.product_id)}>
                    {t("cart.remove")}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {c?.items.length > 0 && (
        <div className="totals card">
          <dl>
            <dt>{t("cart.subtotal")}</dt>
            <dd>{money(c.subtotal_cents, lang)}</dd>
            {c.discount_cents > 0 && (
              <>
                <dt>{t("cart.discount")}</dt>
                <dd>−{money(c.discount_cents, lang)}</dd>
              </>
            )}
            <dt>{t("cart.gst")}</dt>
            <dd>{money(c.gst_cents, lang)}</dd>
            <dt>{t("cart.qst")}</dt>
            <dd>{money(c.qst_cents, lang)}</dd>
            <dt className="strong">{t("cart.total")}</dt>
            <dd className="strong">{money(c.total_cents, lang)}</dd>
          </dl>
          <label className="field">
            <span className="field-label">{t("cart.promo")}</span>
            <input value={promo} onChange={(e) => setPromo(e.target.value.trim())} maxLength={40} />
            <span className="field-hint">{t("cart.promo_hint")}</span>
          </label>
          <button
            className="btn btn-primary btn-block"
            disabled={blocked || checkout.isPending || !user.email_verified}
            onClick={() => checkout.mutate()}
          >
            {t("cart.checkout")}
          </button>
          <p className="small muted">{t("cart.reservation_note")}</p>
        </div>
      )}
    </section>
  );
}
