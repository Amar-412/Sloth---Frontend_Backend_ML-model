import { useApp } from '../../context/AppContext';
import { AnimatedHero } from '../Liquids/AnimatedHero';
import './ProcessingScreen.css';

export default function ProcessingScreen() {
  const { theme } = useApp();
  const isDark = theme === 'dark';

  return (
    <div
      className="processing-screen"
      role="status"
      aria-live="polite"
      aria-busy="true"
      aria-label="Processing document"
    >
      <AnimatedHero
        title="Sloth is analyzing your document..."
        isDark={isDark}
        fillContainer
        className="processing-screen__hero"
      />
    </div>
  );
}
