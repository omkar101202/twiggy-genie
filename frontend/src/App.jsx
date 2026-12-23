import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "./components/layout/AppLayout.jsx";
import GuestLayout from "./components/layout/GuestLayout.jsx";
import GuestOnly from "./features/auth/GuestOnly.jsx";
import CartPage from "./features/cart/CartPage.jsx";
import ChatPage from "./features/chat/ChatPage.jsx";
import LoginPage from "./features/auth/LoginPage.jsx";
import RequireAuth from "./features/auth/RequireAuth.jsx";
import SignupPage from "./features/auth/SignupPage.jsx";
import HomePage from "./features/home/HomePage.jsx";
import MenuPage from "./features/menu/MenuPage.jsx";
import OrderPage from "./features/orders/OrderPage.jsx";
import OrdersPage from "./features/orders/OrdersPage.jsx";
import ProfilePage from "./features/profile/ProfilePage.jsx";
import SearchPage from "./features/search/SearchPage.jsx";
import HowItWorksPage from "./features/about/HowItWorksPage.jsx";
import Loading from "./components/ui/Loading.jsx";
import { useAuth } from "./features/auth/useAuth.js";

// A public page: with the header when logged in, without it otherwise.
function AnyLayout({ children }) {
  const { user, checking } = useAuth();
  if (checking) return <Loading />;
  return user ? <AppLayout>{children}</AppLayout> : <GuestLayout>{children}</GuestLayout>;
}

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
        path="/search"
        element={
          <RequireAuth>
            <AppLayout>
              <SearchPage />
            </AppLayout>
          </RequireAuth>
        }
      />
      <Route
        path="/restaurants/:id"
        element={
          <RequireAuth>
            <AppLayout>
              <MenuPage />
            </AppLayout>
          </RequireAuth>
        }
      />
      <Route
        path="/cart"
        element={
          <RequireAuth>
            <AppLayout>
              <CartPage />
            </AppLayout>
          </RequireAuth>
        }
      />
      <Route
        path="/genie"
        element={
          <RequireAuth>
            <AppLayout>
              <ChatPage />
            </AppLayout>
          </RequireAuth>
        }
      />
      <Route
        path="/orders"
        element={
          <RequireAuth>
            <AppLayout>
              <OrdersPage />
            </AppLayout>
          </RequireAuth>
        }
      />
      <Route
        path="/orders/:id"
        element={
          <RequireAuth>
            <AppLayout>
              <OrderPage />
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
      <Route path="/how-it-works" element={<AnyLayout><HowItWorksPage /></AnyLayout>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
