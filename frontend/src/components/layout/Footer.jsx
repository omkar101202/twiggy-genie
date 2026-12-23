import { Link } from "react-router-dom";

export const CITIES = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"];
const GITHUB = "https://github.com/omkar101202/twiggy-genie";

// On every page: name and tagline, links, the cities we deliver in, and where it was built.
export default function Footer() {
  const link = "text-gray-600 hover:text-orange-600";
  return (
    <footer className="mt-8 border-t border-orange-100 bg-white">
      <div className="mx-auto grid max-w-6xl gap-6 px-4 py-8 text-sm sm:grid-cols-3 sm:px-6">
        <div>
          <p className="text-base font-bold text-orange-600">Twiggy Genie</p>
          <p className="mt-1 text-gray-500">Order food by chat, safely</p>
        </div>
        <nav aria-label="Footer" className="flex flex-col gap-1.5">
          <Link to="/how-it-works" className={link}>How it works</Link>
          <Link to="/profile#connect" className={link}>Connect your AI assistant</Link>
          <a href={GITHUB} target="_blank" rel="noopener noreferrer" className={link}>GitHub repo ↗</a>
        </nav>
        <div>
          <p className="font-medium text-gray-700">We deliver in</p>
          <p className="mt-1 text-gray-500">{CITIES.join(" · ")}</p>
        </div>
      </div>
      <div className="border-t border-gray-100 py-3 text-center text-xs text-gray-400">
        Built for India AI Open 2026 · Photos from Pexels, for illustration only
      </div>
    </footer>
  );
}
