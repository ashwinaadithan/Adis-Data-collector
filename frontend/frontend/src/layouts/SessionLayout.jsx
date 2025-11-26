import React, { useState, useEffect } from 'react';
import { Outlet, useNavigate, useLocation, useParams } from 'react-router-dom';
import { MessageSquare, Plus, Settings, Database, Menu, X, Sparkles, Trash2, Wifi, WifiOff } from 'lucide-react';
import { sessionAPI, healthAPI } from '../lib/api';
import { toast } from 'sonner';

export const SessionLayout = () => {
    const [sessions, setSessions] = useState([]);
    const [isSidebarOpen, setSidebarOpen] = useState(true);
    const [hoveredSession, setHoveredSession] = useState(null);
    const [backendConnected, setBackendConnected] = useState(null);
    const navigate = useNavigate();
    const location = useLocation();

    // Check backend connection
    const checkBackendConnection = async () => {
        const result = await healthAPI.checkRoot();
        setBackendConnected(result.connected);
        
        if (!result.connected && backendConnected !== false) {
            toast.error('Backend server is not responding. Make sure it\'s running on port 8000.');
        } else if (result.connected && backendConnected === false) {
            toast.success('Backend connection restored!');
        }
    };

    useEffect(() => {
        fetchSessions();
        checkBackendConnection();
        
        // Refresh sessions list periodically
        const interval = setInterval(fetchSessions, 10000); // Every 10 seconds
        
        // Check backend connection every 30 seconds
        const healthInterval = setInterval(checkBackendConnection, 30000);
        
        // Listen for storage changes (when messages/titles are updated)
        const handleStorageChange = (e) => {
            if (e.key && (e.key.startsWith('chat_messages_') || e.key.startsWith('chat_title_'))) {
                fetchSessions();
            }
        };
        
        // Listen for custom events from ChatPage
        const handleSessionUpdate = () => {
            fetchSessions();
        };
        
        window.addEventListener('storage', handleStorageChange);
        window.addEventListener('chatSessionUpdated', handleSessionUpdate);
        
        return () => {
            clearInterval(interval);
            clearInterval(healthInterval);
            window.removeEventListener('storage', handleStorageChange);
            window.removeEventListener('chatSessionUpdated', handleSessionUpdate);
        };
    }, []);
    
    // Also refresh when location changes (user navigates to a session)
    useEffect(() => {
        fetchSessions();
    }, [location.pathname]);

    // Helper to get title from localStorage
    const getTitleFromStorage = (sessionId) => {
        try {
            const title = localStorage.getItem(`chat_title_${sessionId}`);
            return title || null;
        } catch (error) {
            return null;
        }
    };

    // Helper to get last updated time from localStorage
    const getLastUpdatedFromStorage = (sessionId) => {
        try {
            const data = localStorage.getItem(`chat_messages_${sessionId}`);
            if (data) {
                const parsed = JSON.parse(data);
                return parsed.lastUpdated ? new Date(parsed.lastUpdated) : null;
            }
        } catch (error) {
            return null;
        }
        return null;
    };

    const fetchSessions = async () => {
        try {
            const data = await sessionAPI.listSessions();
            let apiSessions = Array.isArray(data) ? data : (data.sessions || []);
            
            // Enhance API sessions with localStorage titles
            apiSessions = apiSessions.map(session => {
                const storedTitle = getTitleFromStorage(session.id);
                return {
                    ...session,
                    title: storedTitle || session.title || 'New Chat',
                    lastUpdated: session.updated_at || session.created_at
                };
            });

            // Get sessions from localStorage that might not be in API yet
            const storageSessionIds = [];
            for (let i = 0; i < localStorage.length; i++) {
                const key = localStorage.key(i);
                if (key && key.startsWith('chat_messages_')) {
                    const id = key.replace('chat_messages_', '');
                    // Skip if already in API sessions or special IDs
                    if (!apiSessions.find(s => s.id === id) && id !== 'new' && id !== 'undefined' && id !== 'null' && id !== 'rag-chat-main') {
                        storageSessionIds.push(id);
                    }
                }
            }

            // Add localStorage-only sessions
            const localSessions = storageSessionIds.map(id => ({
                id,
                title: getTitleFromStorage(id) || 'New Chat',
                lastUpdated: getLastUpdatedFromStorage(id) || new Date().toISOString()
            }));

            // Combine and sort by last updated
            const allSessions = [...apiSessions, ...localSessions].sort((a, b) => {
                const dateA = new Date(a.lastUpdated || 0);
                const dateB = new Date(b.lastUpdated || 0);
                return dateB - dateA; // Most recent first
            });

            setSessions(allSessions);
        } catch (error) {
            console.error("Failed to fetch sessions", error);
            // Still try to show localStorage sessions
            const storageSessionIds = [];
            try {
                for (let i = 0; i < localStorage.length; i++) {
                    const key = localStorage.key(i);
                    if (key && key.startsWith('chat_messages_')) {
                        const id = key.replace('chat_messages_', '');
                        if (id !== 'new' && id !== 'undefined' && id !== 'null' && id !== 'rag-chat-main') {
                            storageSessionIds.push(id);
                        }
                    }
                }
                const localSessions = storageSessionIds.map(id => ({
                    id,
                    title: getTitleFromStorage(id) || 'New Chat',
                    lastUpdated: getLastUpdatedFromStorage(id) || new Date().toISOString()
                }));
                setSessions(localSessions);
            } catch (e) {
                setSessions([]);
            }
        }
    };

    const createNewSession = async () => {
        try {
            const title = `Session ${new Date().toLocaleTimeString()}`;
            const data = await sessionAPI.createSession(title);
            const sessionId = data.id || data.session_id;
            if (sessionId) {
                const newSession = { 
                    id: sessionId, 
                    title: data.title || title,
                    lastUpdated: new Date().toISOString()
                };
                setSessions([newSession, ...sessions]);
                navigate(`/chat/${sessionId}`);
            } else {
                navigate('/chat/new');
            }
        } catch (error) {
            console.error("Failed to create session", error);
            // Navigate to new chat anyway
            navigate('/chat/new');
        }
    };

    const deleteSession = async (sessionId, event) => {
        event.stopPropagation(); // Prevent navigation
        
        if (!window.confirm('Delete this chat session? This cannot be undone.')) {
            return;
        }

        try {
            // Remove from localStorage
            localStorage.removeItem(`chat_messages_${sessionId}`);
            localStorage.removeItem(`chat_title_${sessionId}`);
            
            // Remove from state
            setSessions(prev => prev.filter(s => s.id !== sessionId));
            
            // If we're currently viewing this session, navigate away
            if (location.pathname === `/chat/${sessionId}`) {
                navigate('/chat/new');
            }
            
            toast.success('Session deleted');
        } catch (error) {
            console.error("Failed to delete session", error);
            toast.error('Failed to delete session');
        }
    };

    const formatTimestamp = (timestamp) => {
        if (!timestamp) return '';
        try {
            const date = new Date(timestamp);
            const now = new Date();
            const diffMs = now - date;
            const diffMins = Math.floor(diffMs / 60000);
            const diffHours = Math.floor(diffMs / 3600000);
            const diffDays = Math.floor(diffMs / 86400000);

            if (diffMins < 1) return 'Just now';
            if (diffMins < 60) return `${diffMins}m ago`;
            if (diffHours < 24) return `${diffHours}h ago`;
            if (diffDays < 7) return `${diffDays}d ago`;
            return date.toLocaleDateString();
        } catch {
            return '';
        }
    };

    const isActive = (path) => location.pathname === path;

    return (
        <div className="flex h-screen bg-black text-white overflow-hidden">
            {/* Sidebar Toggle (Mobile) */}
            {!isSidebarOpen && (
                <button
                    onClick={() => setSidebarOpen(true)}
                    className="fixed top-4 left-4 z-50 md:hidden p-2 bg-zinc-900 rounded-md border border-zinc-800"
                >
                    <Menu size={20} />
                </button>
            )}

            {/* Sidebar */}
            <div className={`${isSidebarOpen ? 'w-64' : 'w-0'} transition-all duration-300 bg-zinc-950 border-r border-zinc-800 flex flex-col overflow-hidden`}>
                {/* Header */}
                <div className="p-4 border-b border-zinc-800">
                    <div className="flex justify-between items-center mb-2">
                        <div className="font-bold text-lg">ADIS</div>
                        <button onClick={() => setSidebarOpen(false)} className="md:hidden p-1 hover:bg-zinc-900 rounded">
                            <X size={18} />
                        </button>
                    </div>
                    {/* Backend Connection Status */}
                    <div className="flex items-center gap-2 text-xs">
                        {backendConnected === null ? (
                            <div className="flex items-center gap-1 text-zinc-500">
                                <div className="w-2 h-2 bg-zinc-600 rounded-full animate-pulse"></div>
                                <span>Checking backend...</span>
                            </div>
                        ) : backendConnected ? (
                            <div className="flex items-center gap-1 text-green-500">
                                <Wifi size={12} />
                                <span>Backend connected</span>
                            </div>
                        ) : (
                            <div className="flex items-center gap-1 text-red-500">
                                <WifiOff size={12} />
                                <span>Backend offline</span>
                            </div>
                        )}
                    </div>
                </div>

                {/* New Session Button */}
                <div className="p-3">
                    <button
                        onClick={createNewSession}
                        className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-white text-black rounded-md hover:bg-zinc-200 transition-colors font-medium"
                    >
                        <Plus size={18} />
                        <span>New Chat</span>
                    </button>
                </div>

                {/* Sessions List */}
                <div className="flex-1 overflow-y-auto px-3 py-2">
                    {sessions.length === 0 ? (
                        <div className="text-center text-zinc-500 text-sm py-8">
                            No chat sessions yet.<br />Click "New Chat" to start!
                        </div>
                    ) : (
                        sessions.map((session) => (
                            <div
                                key={session.id}
                                onMouseEnter={() => setHoveredSession(session.id)}
                                onMouseLeave={() => setHoveredSession(null)}
                                className="relative mb-1"
                            >
                                <button
                                    onClick={() => navigate(`/chat/${session.id}`)}
                                    className={`w-full flex items-start gap-2 px-3 py-2 rounded-md text-sm transition-colors text-left ${
                                        isActive(`/chat/${session.id}`)
                                            ? 'bg-zinc-800 text-white'
                                            : 'text-zinc-400 hover:bg-zinc-900 hover:text-white'
                                    }`}
                                >
                                    <MessageSquare size={16} className="mt-0.5 flex-shrink-0" />
                                    <div className="flex-1 min-w-0">
                                        <div className="truncate">{session.title}</div>
                                        {session.lastUpdated && (
                                            <div className="text-xs text-zinc-600 mt-0.5">
                                                {formatTimestamp(session.lastUpdated)}
                                            </div>
                                        )}
                                    </div>
                                    {hoveredSession === session.id && (
                                        <button
                                            onClick={(e) => deleteSession(session.id, e)}
                                            className="flex-shrink-0 p-1 hover:bg-red-500/20 rounded text-red-400 hover:text-red-300 transition-colors"
                                            title="Delete session"
                                        >
                                            <Trash2 size={14} />
                                        </button>
                                    )}
                                </button>
                            </div>
                        ))
                    )}
                </div>

                {/* Footer */}
                <div className="p-3 border-t border-zinc-800 space-y-1">
                    <button
                        onClick={() => navigate('/rag-chat')}
                        className={`w-full flex items-center gap-2 px-3 py-2 rounded-md text-sm transition-colors ${isActive('/rag-chat') ? 'bg-zinc-800 text-white' : 'text-zinc-400 hover:bg-zinc-900 hover:text-white'
                            }`}
                    >
                        <Sparkles size={18} />
                        <span>RAG Chat</span>
                    </button>
                    <button
                        onClick={() => navigate('/database')}
                        className={`w-full flex items-center gap-2 px-3 py-2 rounded-md text-sm transition-colors ${isActive('/database') ? 'bg-zinc-800 text-white' : 'text-zinc-400 hover:bg-zinc-900 hover:text-white'
                            }`}
                    >
                        <Database size={18} />
                        <span>Database</span>
                    </button>
                    <button
                        onClick={() => navigate('/settings')}
                        className={`w-full flex items-center gap-2 px-3 py-2 rounded-md text-sm transition-colors ${isActive('/settings') ? 'bg-zinc-800 text-white' : 'text-zinc-400 hover:bg-zinc-900 hover:text-white'
                            }`}
                    >
                        <Settings size={18} />
                        <span>Settings</span>
                    </button>
                </div>
            </div>

            {/* Main Content */}
            <div className="flex-1 flex flex-col overflow-hidden">
                <Outlet />
            </div>
        </div>
    );
};
