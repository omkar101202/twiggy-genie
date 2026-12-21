import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "./components/layout/AppLayout.jsx";
import GuestLayout from "./components/layout/GuestLayout.jsx";
import GuestOnly from "./features/auth/GuestOnly.jsx";
import LoginPage from "./features/auth/LoginPage.jsx";
import RequireAuth from "./features/auth/RequireAuth.jsx";
import SignupPage from "./features/auth/SignupPage.jsx";
import HomePage from "./features/home/HomePage.jsx";
import ProfilePage from "./features/profile/ProfilePage.jsx";

// Which page shows at which address. Each page lives in its own features/ folder.
export default function App() {
  return (
    <Routes>
      <Route
        path="/"
        element={
          <RequireAuth>
            <AppLayout>
              <HomePage />
            </AppLayout>
          </RequireAuth>
        }
      />
      <Route
        path="/profile"
        element={
          <RequireAuth>
            <AppLayout>
              <ProfilePage />
            </AppLayout>
          </RequireAuth>
        }
      />
      <Route
        path="/login"
        element={
          <GuestOnly>
            <GuestLayout>
              <LoginPage />
            </GuestLayout>
          </GuestOnly>
        }
      />
      <Route
        path="/signup"
        element={
          <GuestOnly>
            <GuestLayout>
              <SignupPage />
            </GuestLayout>
          </GuestOnly>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
