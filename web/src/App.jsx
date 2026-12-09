import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { RequireRole } from "./components/Guards";
import Home from "./pages/Home";
import Catalog from "./pages/Catalog";
import Product from "./pages/Product";
import Stores from "./pages/Stores";
import Cart from "./pages/Cart";
import { ForgotPassword, Login, Mfa, Register, ResetPassword, VerifyEmail } from "./pages/Auth";
import { OrderDetail, Orders, SimulatedCheckout } from "./pages/Orders";
import { PrivacyCenter, Profile } from "./pages/Account";
import { NotFound, PrivacyPolicy } from "./pages/Static";
import { Spinner } from "./components/ui";

// Section administration chargée à la demande : les clients ne téléchargent pas les graphiques.
const AdminLayout = lazy(() => import("./pages/admin/AdminLayout"));
const AdminDashboard = lazy(() => import("./pages/admin/AdminDashboard"));
const AdminProducts = lazy(() => import("./pages/admin/AdminProducts"));
const other = () => import("./pages/admin/AdminOther");
const AdminUsers = lazy(() => other().then((m) => ({ default: m.AdminUsers })));
const AdminPromotions = lazy(() => other().then((m) => ({ default: m.AdminPromotions })));
const AdminReviews = lazy(() => other().then((m) => ({ default: m.AdminReviews })));
const AdminAudit = lazy(() => other().then((m) => ({ default: m.AdminAudit })));
const AdminKb = lazy(() => other().then((m) => ({ default: m.AdminKb })));

const client = (el) => <RequireRole roles={["client"]}>{el}</RequireRole>;
const anyUser = (el) => <RequireRole roles={["client", "clerk", "manager", "admin"]}>{el}</RequireRole>;

export default function App() {
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="catalog" element={<Catalog />} />
          <Route path="search" element={<Catalog searchMode />} />
          <Route path="products/:id" element={<Product />} />
          <Route path="stores" element={<Stores />} />
          <Route path="privacy" element={<PrivacyPolicy />} />
          <Route path="cart" element={<Cart />} />
          <Route path="login" element={<Login />} />
          <Route path="mfa" element={<Mfa />} />
          <Route path="register" element={<Register />} />
          <Route path="verify-email" element={<VerifyEmail />} />
          <Route path="forgot-password" element={<ForgotPassword />} />
          <Route path="reset-password" element={<ResetPassword />} />
          <Route path="checkout/simulated" element={client(<SimulatedCheckout />)} />
          <Route path="orders/:id" element={client(<OrderDetail />)} />
          <Route path="account/orders" element={client(<Orders />)} />
          <Route path="account/orders/:id" element={client(<OrderDetail />)} />
          <Route path="account/profile" element={anyUser(<Profile />)} />
          <Route path="account/privacy" element={anyUser(<PrivacyCenter />)} />
          <Route
            path="admin"
            element={
              <RequireRole roles={["admin"]}>
                <AdminLayout />
              </RequireRole>
            }
          >
            <Route index element={<AdminDashboard />} />
            <Route path="products" element={<AdminProducts />} />
            <Route path="users" element={<AdminUsers />} />
            <Route path="promotions" element={<AdminPromotions />} />
            <Route path="reviews" element={<AdminReviews />} />
            <Route path="audit" element={<AdminAudit />} />
            <Route path="kb" element={<AdminKb />} />
          </Route>
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
