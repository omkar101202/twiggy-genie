import { useEffect, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";

// The search box in the header. Enter opens /search?query=...
export default function HeaderSearch() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [params] = useSearchParams();
  const current = pathname === "/search" ? (params.get("query") ?? "") : "";
  const [text, setText] = useState(current);

  useEffect(() => setText(current), [current]);

  return (
    <form
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        const q = text.trim();
        navigate(q ? `/search?query=${encodeURIComponent(q)}` : "/search");
      }}
      className="w-full max-w-md"
    >
      <input
        type="search"
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Search for dishes, cuisines or restaurants"
        aria-label="Search"
        maxLength={100}
        className="w-full rounded-full border border-gray-300 bg-gray-50 px-4 py-2 text-sm focus:border-orange-500 focus:bg-white focus:outline-none focus:ring-1 focus:ring-orange-500"
      />
    </form>
  );
}
