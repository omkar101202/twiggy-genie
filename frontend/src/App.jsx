import PageShell from "./components/layout/PageShell.jsx";
import HomePage from "./features/home/HomePage.jsx";

// Top-level layout. Page switching (login, profile, ...) is added here in later features.
export default function App() {
  return (
    <PageShell>
      <HomePage />
    </PageShell>
  );
}
