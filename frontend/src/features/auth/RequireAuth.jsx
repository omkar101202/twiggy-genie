import { Navigate } from "react-router-dom";
import Loading from "../../components/ui/Loading.jsx";
import { useAuth } from "./useAuth.js";

// Wraps pages that need a logged-in user; everyone else is sent to /login.
export default function RequireAuth({ children }) {
  const { user, checking } = useAuth();
  if (checking) return <Loading />;
  return user ? children : <Navigate to="/login" replace />;
}
