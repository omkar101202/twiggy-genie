import { Link, useNavigate } from "react-router-dom";
import Card from "../../components/ui/Card.jsx";
import AuthForm from "./AuthForm.jsx";
import { useAuth } from "./useAuth.js";

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();

  return (
    <Card>
      <h1 className="text-2xl font-bold text-orange-600 text-center">Log in to Twiggy Genie</h1>
      <div className="mt-6">
        <AuthForm
          submitLabel="Log in"
          passwordAutoComplete="current-password"
          onSubmit={async (email, password) => {
            await login(email, password);
            navigate("/", { replace: true });
          }}
        />
      </div>
      <p className="mt-6 text-center text-sm text-gray-500">
        New here?{" "}
        <Link to="/signup" className="text-orange-600 font-medium hover:underline">
          Create an account
        </Link>
      </p>
    </Card>
  );
}
