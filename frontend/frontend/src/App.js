import React from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { Toaster } from './components/ui/sonner';
import { SessionLayout } from './layouts/SessionLayout';
import { ChatPage } from './pages/ChatPage';
import { RAGChatPage } from './pages/RAGChatPage';
import SettingsPage from './pages/SettingsPage';
import DatabasePage from './pages/DatabasePage';
import './App.css';

function App() {
  return (
    <Router>
      <Toaster position="bottom-right" theme="dark" />
      <Routes>
        <Route element={<SessionLayout />}>
          <Route path="/" element={<Navigate to="/chat/new" replace />} />
          <Route path="/chat/:sessionId" element={<ChatPage />} />
          <Route path="/rag-chat" element={<RAGChatPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/database" element={<DatabasePage />} />
        </Route>
      </Routes>
    </Router>
  );
}

export default App;