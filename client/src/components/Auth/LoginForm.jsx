import { useState } from 'react';
import { useAuth } from '../../context/AuthContext';

export default function LoginForm() {
  const { loginUser, setAuthView } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);

    const result = await loginUser(email, password);
    if (!result.success) setError(result.error);

    setSubmitting(false);
  };

  return (
    <form className="auth-form" onSubmit={handleSubmit} noValidate>
      <h2 className="auth-form__title">Welcome back</h2>
      <p className="auth-form__subtitle">Sign in to continue with Sloth</p>

      {error && (
        <p className="auth-error" role="alert">
          {error}
        </p>
      )}

      <label className="auth-field">
        <span className="auth-field__label">Email</span>
        <input
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="Enter your email"
          autoComplete="email"
          disabled={submitting}
        />
      </label>

      <label className="auth-field">
        <span className="auth-field__label">Password</span>
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Enter your password"
          autoComplete="current-password"
          disabled={submitting}
        />
      </label>

      <button type="submit" className="auth-btn auth-btn--primary" disabled={submitting}>
        {submitting ? 'Signing in…' : 'Login'}
      </button>

      <button
        type="button"
        className="auth-btn auth-btn--secondary"
        onClick={() => {
          setError('');
          setAuthView('register');
        }}
        disabled={submitting}
      >
        Create an account
      </button>
    </form>
  );
}
