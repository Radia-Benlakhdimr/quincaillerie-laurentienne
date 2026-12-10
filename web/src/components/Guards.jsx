import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../api/AuthContext";
import { Spinner } from "./ui";

/** Protège une route côté client. Le serveur revérifie TOUJOURS (ENF-04) : ceci n'est que l'ergonomie. */
export function RequireRole({ roles, children }) {
  const { user, ready, mfa } = useAuth();
  const location = useLocation();
  if (!ready) return <Spinner />;
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(location.pathname)}`} replace />;
  if (mfa?.required) return <Navigate to="/mfa" replace />;
  if (!roles.includes(user.role)) return <Navigate to="/" replace />;
  return children;
}
