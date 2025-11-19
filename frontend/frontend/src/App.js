import React, { useEffect, useState } from 'react';
import { BrowserRouter as Router, Routes, Route, NavLink, Navigate } from 'react-router-dom';
import { Toaster } from './components/ui/sonner';
import { Button } from './components/ui/button';
import { StatsCards } from './components/StatsCards';
import { Database, MessageSquare, Settings, Server, Layers, Menu, X } from 'lucide-react';
import CollectionPage from './pages/CollectionPage';
import DatabasePage from './pages/DatabasePage';
import RAGQueryPage from './pages/RAGQueryPage';
import SettingsPage from './pages/SettingsPage';
import MCPPage from './pages/MCPPage';
import { collectionAPI } from './lib/api';
import './App.css';

const NavItem = ({ to, icon: Icon, label, onClick }) => (
  <NavLink
    to={to}
    onClick={onClick}
    className={({ isActive }) =>
      `flex items-center gap-3 px-4 py-3 rounded-lg smooth-transition ${
        isActive
          ? 'bg-primary text-primary-foreground'
          : 'hover:bg-muted text-muted-foreground hover:text-foreground'
      }`
    }
  >
    <Icon className="w-5 h-5" />
    <span className="font-medium">{label}</span>
  </NavLink>
);

function App() {
  const [stats, setStats] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);

  useEffect(() => {
    fetchStats();
    const interval = setInterval(fetchStats, 30000); // Refresh every 30s
    return () => clearInterval(interval);
  }, []);

  const fetchStats = async () => {
    try {
      const data = await collectionAPI.getStats();
      setStats(data);
    } catch (error) {
      console.error('Failed to fetch stats:', error);
    } finally {
      setIsLoading(false);
    }
  };

  const closeMobileMenu = () => setIsMobileMenuOpen(false);

  return (
    <Router>
      <div className="min-h-screen bg-background dark">
        {/* Header */}
        <header className="border-b border-border bg-card/50 backdrop-blur sticky top-0 z-50">
          <div className="container mx-auto px-4 sm:px-6 lg:px-8">
            <div className="flex items-center justify-between h-16">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-primary to-accent flex items-center justify-center">
                  <Layers className="w-6 h-6 text-primary-foreground" />
                </div>
                <div>
                  <h1 className="text-xl font-heading font-bold">ADIS-Core</h1>
                  <p className="text-xs text-muted-foreground">Multi-Agent RAG System</p>
                </div>
              </div>

              <Button
                variant="ghost"
                size="icon"
                className="lg:hidden"
                onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)}
              >
                {isMobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
              </Button>
            </div>
          </div>
        </header>

        <div className="container mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="flex flex-col lg:flex-row gap-6">
            {/* Sidebar */}
            <aside
              className={`${
                isMobileMenuOpen ? 'block' : 'hidden'
              } lg:block w-full lg:w-64 flex-shrink-0`}
            >
              <nav className="space-y-2 sticky top-24">
                <NavItem to="/collection" icon={Database} label="Collection" onClick={closeMobileMenu} />
                <NavItem to="/database" icon={Database} label="Database" onClick={closeMobileMenu} />
                <NavItem to="/rag" icon={MessageSquare} label="RAG Query" onClick={closeMobileMenu} />
                <NavItem to="/settings" icon={Settings} label="Settings" onClick={closeMobileMenu} />
                <NavItem to="/mcp" icon={Server} label="MCP Server" onClick={closeMobileMenu} />
              </nav>
            </aside>

            {/* Main Content */}
            <main className="flex-1 min-w-0">
              <div className="space-y-6">
                {/* Stats Cards */}
                <StatsCards stats={stats} isLoading={isLoading} />

                {/* Page Routes */}
                <Routes>
                  <Route path="/" element={<Navigate to="/collection" replace />} />
                  <Route path="/collection" element={<CollectionPage />} />
                  <Route path="/database" element={<DatabasePage />} />
                  <Route path="/rag" element={<RAGQueryPage />} />
                  <Route path="/settings" element={<SettingsPage />} />
                  <Route path="/mcp" element={<MCPPage />} />
                </Routes>
              </div>
            </main>
          </div>
        </div>

        {/* Footer */}
        <footer className="border-t border-border mt-12 py-6">
          <div className="container mx-auto px-4 sm:px-6 lg:px-8">
            <div className="text-center text-sm text-muted-foreground">
              <p>ADIS-Core &copy; 2024 - Advanced Multi-Agent RAG System</p>
            </div>
          </div>
        </footer>

        {/* Toast Notifications */}
        <Toaster position="top-right" richColors />
      </div>
    </Router>
  );
}

export default App;