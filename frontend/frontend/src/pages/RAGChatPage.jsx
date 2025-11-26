import React, { useState, useRef, useEffect } from 'react';
import { Send, Loader2, Sparkles, Trash2 } from 'lucide-react';
import { ragAPI } from '../lib/api';
import { toast } from 'sonner';
import { useChatPersistence } from '../hooks/useChatPersistence';

export const RAGChatPage = () => {
    const [input, setInput] = useState('');
    const [messages, setMessages] = useState([]);
    const [isLoading, setIsLoading] = useState(false);
    const scrollRef = useRef(null);
    const hasLoadedMessages = useRef(false);
    
    // Use a fixed chat ID for RAG chat to persist messages
    const RAG_CHAT_ID = 'rag-chat-main';
    
    // Initialize persistence - this will auto-save messages
    const { loadMessages, clearMessages } = useChatPersistence(RAG_CHAT_ID, messages, setMessages);

    // Load messages on mount
    useEffect(() => {
        if (!hasLoadedMessages.current) {
            const storedMessages = loadMessages(RAG_CHAT_ID);
            if (storedMessages && storedMessages.length > 0) {
                setMessages(storedMessages);
            }
            hasLoadedMessages.current = true;
        }
    }, []);

    // Handle clearing the conversation
    const handleClearChat = () => {
        if (window.confirm('Are you sure you want to clear this conversation? This action cannot be undone.')) {
            setMessages([]);
            clearMessages(RAG_CHAT_ID);
            toast.success('Conversation cleared');
        }
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!input.trim() || isLoading) return;

        const userMessage = { role: 'user', content: input, timestamp: new Date().toISOString() };
        setMessages(prev => [...prev, userMessage]);
        setInput('');
        setIsLoading(true);

        try {
            setMessages(prev => [...prev, { role: 'assistant', content: 'Thinking...', isThinking: true }]);

            const result = await ragAPI.generateResponse({
                query: userMessage.content,
                top_k: 5
            });

            setMessages(prev => {
                const filtered = prev.filter(m => !m.isThinking);
                return [...filtered, {
                    role: 'assistant',
                    content: result.response || result.answer || 'No response generated.',
                    sources: result.sources || [],
                    timestamp: new Date().toISOString()
                }];
            });

        } catch (error) {
            setMessages(prev => {
                const filtered = prev.filter(m => !m.isThinking);
                return [...filtered, {
                    role: 'assistant',
                    content: `Error: ${error.message}`,
                    isError: true,
                    timestamp: new Date().toISOString()
                }];
            });
            toast.error("Failed to get response");
        } finally {
            setIsLoading(false);
        }
    };

    useEffect(() => {
        if (scrollRef.current) {
            scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
        }
    }, [messages]);

    return (
        <div className="flex flex-col h-full bg-black">
            {/* Header with Clear Button */}
            {messages.length > 0 && (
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
                {messages.length === 0 ? (
                    <div className="h-full flex flex-col items-center justify-center text-zinc-500 space-y-4">
                        <Sparkles className="w-12 h-12" />
                        <div className="text-center max-w-md">
                            <h3 className="text-lg font-medium text-white mb-2">Ask questions about your data</h3>
                            <p className="text-sm">I'll search through all collected records and provide answers based on the data.</p>
                        </div>
                    </div>
                ) : (
                    <div className="max-w-3xl mx-auto space-y-6">
                        {messages.map((msg, idx) => (
                            <div key={idx} className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                                <div className={`max-w-[80%] rounded-lg px-4 py-2.5 ${msg.role === 'user'
                                        ? 'bg-white text-black'
                                        : 'bg-zinc-900 text-white border border-zinc-800'
                                    }`}>
                                    {msg.isThinking ? (
                                        <div className="flex items-center gap-2">
                                            <Loader2 size={14} className="animate-spin" />
                                            <span>{msg.content}</span>
                                        </div>
                                    ) : (
                                        <>
                                            <div className="text-sm whitespace-pre-wrap">{msg.content}</div>
                                            {msg.sources && msg.sources.length > 0 && (
                                                <div className="mt-3 pt-3 border-t border-zinc-700">
                                                    <div className="text-xs text-zinc-400 mb-2">Sources:</div>
                                                    {msg.sources.map((source, i) => (
                                                        <div key={i} className="text-xs text-zinc-500 mb-1">
                                                            • {source.title || source.url}
                                                        </div>
                                                    ))}
                                                </div>
                                            )}
                                        </>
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
                        placeholder="Ask a question about your collected data..."
                        className="w-full bg-zinc-900 border border-zinc-800 rounded-lg pl-4 pr-12 py-3 text-sm text-white placeholder:text-zinc-500 focus:outline-none focus:border-zinc-700"
                        disabled={isLoading}
                    />
                    <button
                        type="submit"
                        disabled={!input.trim() || isLoading}
                        className="absolute right-2 top-2 p-1.5 bg-white text-black rounded-md hover:bg-zinc-200 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                    >
                        {isLoading ? <Loader2 size={18} className="animate-spin" /> : <Send size={18} />}
                    </button>
                </form>
            </div>
        </div>
    );
};
