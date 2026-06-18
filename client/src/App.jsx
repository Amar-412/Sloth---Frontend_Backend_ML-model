import { AuthProvider, useAuth } from './context/AuthContext';
import { AppProvider } from './context/AppContext';
import AuthPage from './components/Auth/AuthPage';
import MainApp from './components/MainApp/MainApp';
import './components/Auth/Auth.css';

function AppRouter() {
  const { isAuthenticated, isLoading, user } = useAuth();

  if (isLoading) {
    return (
      <div className="auth-page auth-page--loading" data-theme="dark">
        <div className="auth-loading">
          <span className="auth-brand__logo" aria-hidden="true">🦥</span>
          <p>Loading Sloth…</p>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <AuthPage />;
  }

  return (
    <AppProvider key={user.id} initialUser={user}>
      <MainApp />
    </AppProvider>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AppRouter />
    </AuthProvider>
  );
}
