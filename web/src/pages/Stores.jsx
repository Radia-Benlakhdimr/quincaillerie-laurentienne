import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { get } from "../api/client";
import { Spinner } from "../components/ui";

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

export default function Stores() {
  const { t } = useTranslation();
  const stores = useQuery({ queryKey: ["stores"], queryFn: () => get("/stores") });
  if (stores.isLoading) return <Spinner />;
  return (
    <>
      <h1>{t("stores.title")}</h1>
      <div className="grid stores">
        {stores.data?.map((s) => (
          <article key={s.id} className="card">
            <h2 className="h3">{s.name}</h2>
            <address>
              {s.address}
              <br />
              <a href={`tel:${s.phone.replaceAll(" ", "").replace("-", "")}`}>{s.phone}</a>
            </address>
            <table className="hours">
              <caption className="sr-only">{t("stores.hours")}</caption>
              <tbody>
                {DAYS.map((d) => (
                  <tr key={d}>
                    <th scope="row">{t(`days.${d}`)}</th>
                    <td>{s.opening_hours?.[d] ? s.opening_hours[d].join(" – ") : t("stores.closed")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </article>
        ))}
      </div>
    </>
  );
}
