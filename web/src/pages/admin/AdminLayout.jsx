import { NavLink, Outlet } from "react-router-dom";
import { useTranslation } from "react-i18next";

export default function AdminLayout() {
  const { t } = useTranslation();
  const links = [
    ["/admin", "admin.dashboard", true],
    ["/admin/products", "admin.products"],
    ["/admin/users", "admin.users"],
    ["/admin/promotions", "admin.promotions"],
    ["/admin/reviews", "admin.reviews"],
    ["/admin/audit", "admin.audit"],
    ["/admin/kb", "admin.kb"],
  ];
  return (
    <div className="admin">
      <nav className="admin-nav" aria-label={t("nav.admin")}>
        {links.map(([to, key, end]) => (
          <NavLink key={to} to={to} end={end}>
            {t(key)}
          </NavLink>
        ))}
      </nav>
      <div className="admin-content">
        <Outlet />
      </div>
    </div>
  );
}
