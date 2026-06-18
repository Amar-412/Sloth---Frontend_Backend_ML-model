import { useApp } from '../../context/AppContext';
import './LoadingScreen.css';

export default function LoadingScreen() {
  const { loadingMessage } = useApp();

  return (
    <div className="loading-screen" aria-live="polite" aria-busy="true">
      <div className="loading-gradient loading-gradient--1" />
      <div className="loading-gradient loading-gradient--2" />
      <div className="loading-gradient loading-gradient--3" />
      <div className="loading-content">
        <span className="loading-logo">🦥</span>
        <p className="loading-text">{loadingMessage}</p>
        <div className="loading-dots" aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
      </div>
    </div>
  );
}
