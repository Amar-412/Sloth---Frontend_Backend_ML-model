import { useState } from 'react';
import { useAuth } from '../../context/AuthContext';

export default function RegisterForm() {
  const { registerUser, setAuthView } = useAuth();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);

    const result = await registerUser({ name, email, password, confirmPassword });
    if (result.success) {
      setAuthView('login');
    } else {
      setError(result.error);
    }

    setSubmitting(false);
  };

  return (
    <form className="auth-form" onSubmit={handleSubmit} noValidate>
      <h2 className="auth-form__title">Create account</h2>

      {error && (
        <p className="auth-error" role="alert">
          {error}
        </p>
      )}

      <label className="auth-field">
        <span className="auth-field__label">Name</span>
        <input
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Your name"
          autoComplete="name"
          disabled={submitting}
        />
      </label>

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
          placeholder="At least 6 characters"
          autoComplete="new-password"
          disabled={submitting}
        />
      </label>

      <label className="auth-field">
        <span className="auth-field__label">Confirm password</span>
        <input
          type="password"
          value={confirmPassword}
          onChange={(e) => setConfirmPassword(e.target.value)}
          placeholder="Repeat password"
          autoComplete="new-password"
          disabled={submitting}
        />
      </label>

      <button type="submit" className="auth-btn auth-btn--primary" disabled={submitting}>
        {submitting ? 'Creating account…' : 'Register'}
      </button>

      <button
        type="button"
        className="auth-btn auth-btn--secondary"
        onClick={() => {
          setError('');
          setAuthView('login');
        }}
        disabled={submitting}
      >
        Already have an account?
      </button>
    </form>
  );
}
