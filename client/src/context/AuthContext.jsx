import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { loginUser as authLogin, registerUser as authRegister, logoutUser as authLogout } from '../services/authService';

const AuthContext = createContext(null);
const STORAGE_KEY = 'sloth_user';

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [authView, setAuthView] = useState('login');

  useEffect(() => {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored) {
      try {
        const parsed = JSON.parse(stored);
        if (parsed?.id) {
          setUser(parsed);
        }
      } catch (error) {
        localStorage.removeItem(STORAGE_KEY);
      }
    }
    setIsLoading(false);
  }, []);

  useEffect(() => {
    if (user) {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(user));
    } else {
      localStorage.removeItem(STORAGE_KEY);
    }
  }, [user]);

  const loginUser = useCallback(async (email, password) => {
    const result = await authLogin(email, password);
    if (result.success) setUser(result.user);
    return result;
  }, []);

  const registerUser = useCallback(async (data) => {
    const result = await authRegister(data);
    return result;
  }, []);

  const logoutUser = useCallback(() => {
    authLogout();
    setUser(null);
    setAuthView('login');
    localStorage.removeItem(STORAGE_KEY);
  }, []);

  const updateUser = useCallback((updates) => {
    setUser((current) => (current ? { ...current, ...updates } : current));
  }, []);

  const value = {
    user,
    isAuthenticated: Boolean(user),
    isLoading,
    authView,
    setAuthView,
    loginUser,
    registerUser,
    logoutUser,
    updateUser,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
