import { Navigate } from "react-router-dom";
import Loading from "../../components/ui/Loading.jsx";
import { useAuth } from "./useAuth.js";

// Wraps the login and sign-up pages; someone already logged in goes straight home.
export default function GuestOnly({ children }) {
  const { user, checking } = useAuth();
  if (checking) return <Loading />;
  return user ? <Navigate to="/" replace /> : children;
}
