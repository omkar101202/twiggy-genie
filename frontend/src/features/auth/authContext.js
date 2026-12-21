import { createContext } from "react";

// Holds { user, checking, login, signup, logout } for the whole app. Filled in by AuthProvider.
export const AuthContext = createContext(null);
