import { useLocation } from "react-router-dom";
import Landing from "../pages/Landing";
import { useAuth } from "./AuthContext";
import { ProtectedRoute } from "./ProtectedRoute";

/**
 * Layout gate for every screen that needs a session.
 * A visitor who is not signed in and opens "/" sees the public home page (no login needed).
 * Any other address still redirects to /login, and a signed-in person at "/" still gets the dashboard.
 */
export function AppGate() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  if (!user && pathname === "/") return <Landing />;
  return <ProtectedRoute />;
}
