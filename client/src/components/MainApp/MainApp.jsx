import { AnimatePresence, motion } from 'framer-motion';
import { useApp } from '../../context/AppContext';
import Sidebar from '../Sidebar/Sidebar';
import Navbar from '../Navbar/Navbar';
import ChatArea from '../ChatArea/ChatArea';
import ProfilePage from '../ProfilePage/ProfilePage';
import ProcessingScreen from '../ProcessingScreen/ProcessingScreen';
import '../../styles/layout.css';

const CONTENT_TRANSITION = { duration: 0.4, ease: 'easeInOut' };

export default function MainApp() {
  const { theme, view, sidebarOpen, setSidebarOpen, isThinking, analysisState, isProcessingDocument } =
    useApp();
  const isAmbientThinking =
    isThinking || (analysisState.isAnalyzing && !isProcessingDocument);
  const isDarkThinking = isAmbientThinking && theme === 'dark';

  return (
    <div
      className={`app-layout ${isAmbientThinking ? 'app-layout--thinking' : ''} ${isDarkThinking ? 'app-layout--thinking-aurora' : ''} ${isProcessingDocument ? 'app-layout--document-processing' : ''}`}
      data-theme={theme}
    >
      <div className="thinking-ambient" aria-hidden="true">
        <div className="thinking-ambient__base" />
        <div className="thinking-aurora">
          <div className="aurora-crown" />
          <div className="aurora-curtain aurora-curtain--violet" />
          <div className="aurora-curtain aurora-curtain--blue" />
          <div className="aurora-curtain aurora-curtain--cyan" />
          <div className="aurora-curtain aurora-curtain--green" />
          <div className="aurora-curtain aurora-curtain--gold" />
          <div className="aurora-curtain aurora-curtain--rose" />
          <div className="aurora-shimmer aurora-shimmer--slow" />
          <div className="aurora-shimmer aurora-shimmer--fast" />
          <div className="thinking-aurora__dissolve" />
        </div>
        <div className="thinking-ambient__readability" />
        <div className="thinking-ambient--light" />
      </div>
      <div
        className={`sidebar-overlay ${sidebarOpen ? 'visible' : ''}`}
        onClick={() => setSidebarOpen(false)}
        aria-hidden={!sidebarOpen}
      />
      <Sidebar />
      <div className="main-wrapper">
        <Navbar />
        <main
          className={`main-content ${isProcessingDocument && view === 'chat' ? 'main-content--processing' : ''}`}
        >
          {view === 'profile' ? (
            <ProfilePage />
          ) : (
            <AnimatePresence mode="wait">
              {isProcessingDocument ? (
                <motion.div
                  key="processing"
                  className="main-content-panel"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  transition={CONTENT_TRANSITION}
                >
                  <ProcessingScreen />
                </motion.div>
              ) : (
                <motion.div
                  key="chat"
                  className="main-content-panel"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  transition={CONTENT_TRANSITION}
                >
                  <ChatArea />
                </motion.div>
              )}
            </AnimatePresence>
          )}
        </main>
      </div>
    </div>
  );
}
