import { useAuth } from '../../context/AuthContext';
import RegisterForm from './RegisterForm';
import LoginForm from './LoginForm';
import PerspectiveGrid from '../Liquids/PerspectiveGrid';
import './Auth.css';


export default function AuthPage() {
  const { authView } = useAuth();

  return (
    <div className="auth-page" data-theme="dark">
      <div className="auth-ambient" aria-hidden="true">
        <div className="auth-ambient__orb auth-ambient__orb--1" />
        <div className="auth-ambient__orb auth-ambient__orb--2" />
        <div className="auth-ambient__orb auth-ambient__orb--3" />
      </div>

      <div className="auth-grid" aria-hidden="true">
        <PerspectiveGrid
          className="auth-grid__surface"
          gridSize={32}
          showOverlay={false}
        />
      </div>

      <div className="auth-container">
        <header className="auth-brand">
          <span className="auth-brand__logo" aria-hidden="true">🦥</span>
          <h1 className="auth-brand__title">Sloth</h1>  
        </header>

        <div className={`auth-card-wrapper auth-card-wrapper--${authView}`}>
          <div className="auth-card glass-auth-card">
            {authView === 'login' ? <LoginForm /> : <RegisterForm />}
          </div>
        </div>
      </div>
    </div>
  );
}
