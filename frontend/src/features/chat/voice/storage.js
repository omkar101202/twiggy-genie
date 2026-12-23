// Small choices this browser remembers (speaker switch, the first-time hint).
export function remembered(key, fallback) {
  try {
    return localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}

export function remember(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // storage blocked: the choice still works until the page reloads
  }
}
