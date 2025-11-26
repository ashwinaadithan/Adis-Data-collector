import React, { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Send, Loader2, Sparkles, Trash2, StopCircle } from 'lucide-react';
import { sessionAPI, collectionAPI } from '../lib/api';
import { toast } from 'sonner';
import { useChatPersistence } from '../hooks/useChatPersistence';
import AgentStatus from '../components/AgentStatus';
import SourceStream from '../components/SourceStream';
import DataViewer from '../components/DataViewer';

export const ChatPage = () => {
    const { sessionId } = useParams();
    const navigate = useNavigate();
    const [input, setInput] = useState('');
    const [messages, setMessages] = useState([]);
    const [isCollecting, setIsCollecting] = useState(false);
    const [isLoadingSession, setIsLoadingSession] = useState(false);
    const [isSwitchingSession, setIsSwitchingSession] = useState(false);

    // Real-time state
    const [activeTaskId, setActiveTaskId] = useState(null);
    const [agentStatuses, setAgentStatuses] = useState({
        supervisor: { status: 'idle', message: 'Waiting to start...' },
        search: { status: 'idle', message: 'Waiting for tasks...' },
        verifier: { status: 'idle', message: 'Waiting for sources...' },
        collector: { status: 'idle', message: 'Waiting to extract...' },
        storage: { status: 'idle', message: 'Waiting to store...' },
    });
    const [collectedSources, setCollectedSources] = useState([]);
    const [collectedData, setCollectedData] = useState([]);

    const scrollRef = useRef(null);
    const pollingIntervalRef = useRef(null);
    const wsRef = useRef(null);
    const lastRecordCountRef = useRef(0);
    const hasLoadedFromStorage = useRef(false);
    const currentSessionIdRef = useRef(sessionId);
    const previousSessionIdRef = useRef(sessionId);

    // Get persistence utilities - pass isSwitchingSession flag to prevent auto-save during transitions
    const { loadMessages: loadMessagesFromStorage, clearMessages, saveMessages: manualSaveMessages } = useChatPersistence(
        isSwitchingSession ? null : sessionId,
        messages,
        setMessages
    );

    // Handle clearing the conversation
    const handleClearChat = () => {
        if (window.confirm('Are you sure you want to clear this conversation? This action cannot be undone.')) {
            setMessages([]);
            if (sessionId && sessionId !== 'new') {
                clearMessages(sessionId);
            }
            toast.success('Conversation cleared');
        }
    };

    // Load session data when sessionId changes
    useEffect(() => {
        // Redirect if sessionId is "undefined" (string)
        if (sessionId === 'undefined' || sessionId === 'null') {
            navigate('/chat/new', { replace: true });
            return;
        }

        // Check if we're switching to a different session
        const isSessionChange = previousSessionIdRef.current !== sessionId;

        if (isSessionChange) {
            // Set switching flag to prevent auto-save of old messages
            setIsSwitchingSession(true);

            // Update refs
            previousSessionIdRef.current = sessionId;
            currentSessionIdRef.current = sessionId;

            // IMPORTANT: Clear messages IMMEDIATELY when session changes to prevent showing old session's messages
            setMessages([]);

            // Reset state when session changes
            lastRecordCountRef.current = 0;
            hasLoadedFromStorage.current = false;
            if (pollingIntervalRef.current) {
                clearInterval(pollingIntervalRef.current);
                pollingIntervalRef.current = null;
            }

            // Small delay to ensure state is cleared before loading new data
            setTimeout(() => {
                setIsSwitchingSession(false);
                if (sessionId && sessionId !== 'new' && sessionId !== 'undefined' && sessionId !== 'null') {
                    loadSessionData();
                }
            }, 50);
        } else if (sessionId && sessionId !== 'new' && sessionId !== 'undefined' && sessionId !== 'null') {
            // Same session, just load data if needed
            if (!hasLoadedFromStorage.current) {
                loadSessionData();
            }
        }
    }, [sessionId, navigate]);

    const loadSessionData = async () => {
        // Don't load if sessionId is invalid
        if (!sessionId || sessionId === 'new' || sessionId === 'undefined' || sessionId === 'null') {
            return;
        }

        setIsLoadingSession(true);

        // First, try to load from localStorage
        const storedMessages = loadMessagesFromStorage(sessionId);

        if (storedMessages && storedMessages.length > 0 && !hasLoadedFromStorage.current) {
            // Found stored conversation! Load it immediately
            const taggedMessages = storedMessages.map(msg => ({
                ...msg,
                sessionId: sessionId
            }));
            setMessages(taggedMessages);
            hasLoadedFromStorage.current = true;
            setIsLoadingSession(false);
            return;
        }

        // No stored data or already loaded, try loading from API (fallback)
        try {
            const data = await sessionAPI.getSessionRecords(sessionId);
            if (data.records && data.records.length > 0) {
                // For existing sessions with data, show the DataViewer
                const welcomeMsg = {
                    role: 'agent',
                    content: `📦 Found ${data.records.length} record${data.records.length > 1 ? 's' : ''} in this session`,
                    timestamp: new Date().toISOString(),
                    isWelcome: true,
                    sessionId: sessionId
                };

                const resultMsg = {
                    role: 'agent',
                    content: 'Session Data',
                    isResult: true,
                    data: data.records.map(r => ({ record: r })),
                    timestamp: new Date().toISOString(),
                    sessionId: sessionId
                };

                const allMessages = [welcomeMsg, resultMsg];
                setMessages(allMessages);
                manualSaveMessages(sessionId, allMessages);
            } else if (!storedMessages || storedMessages.length === 0) {
                setMessages([]);
            }
        } catch (error) {
            if (error.response?.status !== 400) {
                console.error("Failed to load session", error);
            }
            if (!storedMessages || storedMessages.length === 0) {
                setMessages([]);
            }
        } finally {
            setIsLoadingSession(false);
        }
    };

    const connectWebSocket = (taskId) => {
        if (wsRef.current) {
            wsRef.current.close();
        }

        const wsUrl = `ws://localhost:8000/api/ws/collection/${taskId}`;
        const ws = new WebSocket(wsUrl);
        wsRef.current = ws;

        ws.onopen = () => {
            console.log('Connected to collection stream');
        };

        ws.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data);

                if (data.type === 'agent_status') {
                    setAgentStatuses(prev => ({
                        ...prev,
                        [data.agent]: {
                            status: data.status,
                            message: data.message,
                            sourcesFound: data.sourcesFound,
                            recordsCollected: data.recordsCollected,
                            avgConfidence: data.avgConfidence
                        }
                    }));
                } else if (data.type === 'log') {
                    // Extract source info from logs if possible
                    if (data.message.includes('Found source') || data.message.includes('http')) {
                        // Simple regex to extract URL
                        const urlMatch = data.message.match(/https?:\/\/[^\s]+/);
                        if (urlMatch) {
                            const url = urlMatch[0];
                            setCollectedSources(prev => {
                                if (prev.some(s => s.url === url)) return prev;
                                return [...prev, {
                                    url,
                                    status: 'processing',
                                    title: new URL(url).hostname
                                }];
                            });
                        }
                    }

                    // Update source status based on logs
                    if (data.message.includes('Verified')) {
                        setCollectedSources(prev => prev.map(s => ({ ...s, status: 'verified' })));
                    }
                } else if (data.type === 'source') {
                    // Add source to SourceStream
                    setCollectedSources(prev => {
                        if (prev.some(s => s.url === data.url)) return prev;
                        return [...prev, {
                            url: data.url,
                            title: data.title,
                            snippet: data.snippet,
                            status: data.status || 'verified'
                        }];
                    });
                } else if (data.type === 'complete') {
                    setIsCollecting(false);
                    fetchFinalResults(taskId);
                    ws.close();
                } else if (data.type === 'error') {
                    toast.error(`Collection error: ${data.error}`);
                    setIsCollecting(false);
                }
            } catch (e) {
                console.error('Error parsing WS message', e);
            }
        };

        ws.onerror = (error) => {
            console.error('WebSocket error:', error);
            setIsCollecting(false);
        };
    };

    const fetchFinalResults = async (taskId) => {
        try {
            // We need to wait a bit for DB to settle or use the session ID
            const sessionToPoll = currentSessionIdRef.current;
            if (sessionToPoll) {
                const data = await sessionAPI.getSessionRecords(sessionToPoll);
                if (data.records) {
                    setCollectedData(data.records.map(r => ({ record: r })));

                    // Update the interactive message to show results
                    setMessages(prev => prev.map(msg => {
                        if (msg.taskId === taskId) {
                            return {
                                ...msg,
                                isResult: true,
                                data: data.records.map(r => ({ record: r }))
                            };
                        }
                        return msg;
                    }));

                    // Save to persistence
                    manualSaveMessages(sessionToPoll, messages);
                }
            }
        } catch (error) {
            console.error("Failed to fetch final results", error);
        }
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!input.trim() || isCollecting) return;

        const userMessage = {
            role: 'user',
            content: input,
            timestamp: new Date().toISOString(),
            sessionId: sessionId  // Tag message with session ID
        };

        const newMessages = [...messages, userMessage];
        setMessages(newMessages);
        setInput('');
        setIsCollecting(true);

        // Manually save to ensure correct session
        if (sessionId && sessionId !== 'new' && sessionId !== 'undefined' && sessionId !== 'null') {
            manualSaveMessages(sessionId, newMessages);
        }

        try {
            // Reset state
            setAgentStatuses({
                supervisor: { status: 'idle', message: 'Starting...' },
                search: { status: 'idle', message: 'Waiting...' },
                verifier: { status: 'idle', message: 'Waiting...' },
                collector: { status: 'idle', message: 'Waiting...' },
                storage: { status: 'idle', message: 'Waiting...' },
            });
            setCollectedSources([]);
            setCollectedData([]);

            // Build request payload
            const requestPayload = {
                query: userMessage.content,
                context: 'general',
                required_fields: ['name', 'description', 'price'],
                max_records: 20
            };

            // Only add session_id if it's a valid session
            if (sessionId && sessionId !== 'new' && sessionId !== 'undefined' && sessionId !== 'null') {
                requestPayload.session_id = sessionId;
            }

            const result = await collectionAPI.collect(requestPayload);
            const taskId = result.task_id;
            setActiveTaskId(taskId);

            // Add interactive message
            const interactiveMsg = {
                role: 'agent',
                content: 'Collection in progress',
                isInteractive: true,
                taskId: taskId,
                timestamp: new Date().toISOString(),
                sessionId: result.session_id || sessionId
            };

            setMessages(prev => {
                const updated = [...prev, interactiveMsg];
                const saveToSessionId = result.session_id || sessionId;
                if (saveToSessionId && saveToSessionId !== 'new') {
                    manualSaveMessages(saveToSessionId, updated);
                }
                return updated;
            });

            // Update URL if we got a new session_id
            const newSessionId = result.session_id;
            if (newSessionId && (sessionId === 'new' || !sessionId || sessionId === 'undefined' || sessionId === 'null')) {
                currentSessionIdRef.current = newSessionId;
                previousSessionIdRef.current = newSessionId;
                navigate(`/chat/${newSessionId}`, { replace: true });
            }

            // Connect WebSocket
            connectWebSocket(taskId);

        } catch (error) {
            setMessages(prev => [...prev, {
                role: 'agent',
                content: `Error: ${error.message}`,
                isError: true,
                timestamp: new Date().toISOString(),
                sessionId: sessionId
            }]);
            toast.error("Collection failed");
            setIsCollecting(false);
        }
    };

    // Auto-scroll to bottom when messages change
    useEffect(() => {
        if (scrollRef.current) {
            scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
        }
    }, [messages]);

    // Cleanup polling on unmount
    useEffect(() => {
        return () => {
            if (pollingIntervalRef.current) {
                clearInterval(pollingIntervalRef.current);
            }
        };
    }, []);

    // Polling removed in favor of WebSocket


    return (
        <div className="flex flex-col h-full bg-black">
            {/* Header with Clear Button */}
            {messages.length > 0 && sessionId && sessionId !== 'new' && (
                <div className="p-3 border-b border-zinc-800 flex justify-end">
                    <button
                        onClick={handleClearChat}
                        className="flex items-center gap-2 px-3 py-1.5 text-xs text-zinc-400 hover:text-white hover:bg-zinc-900 rounded-md transition-colors"
                    >
                        <Trash2 size={14} />
                        Clear conversation
                    </button>
                </div>
            )}

            {/* Messages */}
            <div ref={scrollRef} className="flex-1 overflow-y-auto p-6">
                {isLoadingSession ? (
                    <div className="h-full flex flex-col items-center justify-center text-zinc-500 space-y-4">
                        <Loader2 className="w-12 h-12 animate-spin text-zinc-600" />
                        <div className="text-center max-w-md">
                            <h3 className="text-lg font-medium text-white mb-2">Loading session...</h3>
                            <p className="text-sm">Fetching your collection data</p>
                        </div>
                    </div>
                ) : messages.length === 0 ? (
                    <div className="h-full flex flex-col items-center justify-center text-zinc-500 space-y-4">
                        <Sparkles className="w-12 h-12" />
                        <div className="text-center max-w-md">
                            <h3 className="text-lg font-medium text-white mb-2">Start a new collection</h3>
                            <p className="text-sm">Describe what you want to find. I'll search and extract the data for you.</p>
                        </div>
                    </div>
                ) : (
                    <div className="max-w-3xl mx-auto space-y-6">
                        {messages.map((msg, idx) => (
                            <div key={idx} className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                                <div className={`max-w-[90%] rounded-lg ${msg.role === 'user'
                                    ? 'bg-white text-black px-4 py-2.5'
                                    : 'bg-transparent text-white w-full'
                                    }`}>

                                    {msg.role === 'user' ? (
                                        <span className="text-sm">{msg.content}</span>
                                    ) : msg.isInteractive ? (
                                        <div className="bg-zinc-900/50 border border-zinc-800 rounded-xl p-4 w-full">
                                            <div className="flex items-center gap-2 mb-4 border-b border-zinc-800 pb-2">
                                                <Sparkles className="w-4 h-4 text-blue-400" />
                                                <span className="font-medium text-sm text-zinc-200">AI Agent Workflow</span>
                                                {isCollecting && msg.taskId === activeTaskId && (
                                                    <span className="ml-auto flex items-center gap-1.5 text-[10px] text-blue-400 bg-blue-500/10 px-2 py-0.5 rounded-full">
                                                        <Loader2 className="w-3 h-3 animate-spin" />
                                                        Active
                                                    </span>
                                                )}
                                            </div>

                                            {/* Agent Status Visualization */}
                                            <AgentStatus agents={msg.taskId === activeTaskId ? agentStatuses : {
                                                supervisor: { status: 'complete', message: 'Workflow complete' },
                                                search: { status: 'complete', message: 'Sources found' },
                                                verifier: { status: 'complete', message: 'Sources verified' },
                                                collector: { status: 'complete', message: 'Data collected' },
                                                storage: { status: 'complete', message: 'Data stored' },
                                            }} />

                                            {/* Source Stream */}
                                            <SourceStream sources={msg.taskId === activeTaskId ? collectedSources : []} />

                                            {/* Results Data Viewer */}
                                            {(msg.isResult || (msg.taskId === activeTaskId && !isCollecting && collectedData.length > 0)) && (
                                                <div className="mt-4 animate-in fade-in slide-in-from-bottom-4 duration-500">
                                                    <DataViewer data={msg.data || collectedData} />
                                                </div>
                                            )}
                                        </div>
                                    ) : msg.isResult ? (
                                        <div className="w-full">
                                            <DataViewer data={msg.data} />
                                        </div>
                                    ) : (
                                        <div className="bg-zinc-900 border border-zinc-800 rounded-lg px-4 py-2.5">
                                            <span className="text-sm">{msg.content}</span>
                                        </div>
                                    )}
                                </div>
                            </div>
                        ))}
                    </div>
                )}
            </div>

            {/* Input */}
            <div className="p-4 border-t border-zinc-800">
                <form onSubmit={handleSubmit} className="max-w-3xl mx-auto relative">
                    <input
                        type="text"
                        value={input}
                        onChange={(e) => setInput(e.target.value)}
                        placeholder="What do you want to collect?"
                        className="w-full bg-zinc-900 border border-zinc-800 rounded-lg pl-4 pr-12 py-3 text-sm text-white placeholder:text-zinc-500 focus:outline-none focus:border-zinc-700"
                        disabled={isCollecting}
                    />
                    <button
                        type="submit"
                        disabled={!input.trim() || isCollecting}
                        className="absolute right-2 top-2 p-1.5 bg-white text-black rounded-md hover:bg-zinc-200 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                    >
                        {isCollecting ? <Loader2 size={18} className="animate-spin" /> : <Send size={18} />}
                    </button>
                </form>
            </div>
        </div >
    );
};

export default ChatPage;
