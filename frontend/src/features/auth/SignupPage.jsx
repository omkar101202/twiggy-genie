import { Link, useNavigate } from "react-router-dom";
import Card from "../../components/ui/Card.jsx";
import AuthForm from "./AuthForm.jsx";
import { useAuth } from "./useAuth.js";

export default function SignupPage() {
  const { signup } = useAuth();
  const navigate = useNavigate();

  return (
    <Card>
      <h1 className="text-2xl font-bold text-orange-600 text-center">Create your account</h1>
      <p className="mt-1 text-center text-sm text-gray-500">Passwords need 8 to 128 characters.</p>
      <div className="mt-6">
        <AuthForm
          submitLabel="Sign up"
          passwordAutoComplete="new-password"
          onSubmit={async (email, password) => {
            await signup(email, password);
            navigate("/", { replace: true });
          }}
        />
      </div>
      <p className="mt-6 text-center text-sm text-gray-500">
        Already have an account?{" "}
        <Link to="/login" className="text-orange-600 font-medium hover:underline">
          Log in
        </Link>
      </p>
    </Card>
  );
}
