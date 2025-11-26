import React, { useState, useRef, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Send, Bot, User, Loader2, Sparkles, MessageSquare } from 'lucide-react';
import { ragAPI } from '../lib/api';
import useRAGStore from '../stores/useRAGStore';
import { ConfidenceBadge } from '../components/ConfidenceBadge';
import { toast } from 'sonner';
import ReactMarkdown from 'react-markdown';

const MessageBubble = ({ message }) => {
  const isUser = message.role === 'user';

  return (
    <motion.div
      initial={{ opacity: 0, y: 10, scale: 0.95 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.3 }}
      className={`flex gap-4 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}
    >
      <div className={`w-10 h-10 rounded-full flex items-center justify-center flex-shrink-0 shadow-lg ${isUser
          ? 'bg-white text-black'
          : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
        }`}>
        {isUser ? <User className="w-5 h-5" /> : <Bot className="w-5 h-5" />}
      </div>

      <div className={`flex-1 max-w-[80%] ${isUser ? 'flex justify-end' : ''}`}>
        <div className={`rounded-2xl p-5 shadow-xl backdrop-blur-sm ${isUser
            ? 'bg-white text-black rounded-tr-none'
            : 'bg-white/5 border border-white/10 text-white rounded-tl-none'
          }`}>
          {isUser ? (
            <p className="text-sm leading-relaxed">{message.content}</p>
          ) : (
            <div className="prose prose-sm prose-invert max-w-none text-white/90">
              <ReactMarkdown>{message.content}</ReactMarkdown>
            </div>
          )}

          {message.sources && message.sources.length > 0 && (
            <div className="mt-4 pt-4 border-t border-white/10">
              <p className="text-xs font-mono text-emerald-400 mb-2 flex items-center gap-2">
                <Sparkles className="w-3 h-3" />
                VERIFIED SOURCES
              </p>
              <div className="space-y-2">
                {message.sources.map((source, idx) => (
                  <div key={idx} className="flex items-center gap-3 text-xs bg-black/20 p-2 rounded-lg border border-white/5 hover:border-white/10 transition-colors">
                    <ConfidenceBadge confidence={source.confidence} />
                    <span className="text-white/70 truncate flex-1">{source.name}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </motion.div>
  );
};

export const RAGQueryPage = () => {
  const { messages, addMessage, isLoading, setLoading } = useRAGStore();
  const [query, setQuery] = useState('');
  const scrollRef = useRef(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!query.trim() || isLoading) return;

    const userMessage = {
      role: 'user',
      content: query,
    };

    addMessage(userMessage);
    setQuery('');
    setLoading(true);

    try {
      const response = await ragAPI.generateResponse({
        query: query,
        max_results: 5,
      });

      const assistantMessage = {
        role: 'assistant',
        content: response.response || 'I could not generate a response.',
        sources: response.sources || [],
      };

      addMessage(assistantMessage);
    } catch (error) {
      toast.error('Failed to generate response: ' + error.message);
      addMessage({
        role: 'assistant',
        content: 'Sorry, I encountered an error while processing your request.',
      });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="h-[calc(100vh-12rem)] flex flex-col gap-6">
      {/* Header */}
      <motion.div
        initial={{ opacity: 0, y: -20 }}
        animate={{ opacity: 1, y: 0 }}
        className="glass-panel rounded-xl p-6 flex items-center justify-between"
      >
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-lg bg-emerald-500/10 border border-emerald-500/20">
            <MessageSquare className="w-5 h-5 text-emerald-400" />
          </div>
          <div>
            <h2 className="text-lg font-medium text-white">Neural Query Interface</h2>
            <p className="text-sm text-muted-foreground">Interact with your collected intelligence.</p>
          </div>
        </div>
        <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-white/5 border border-white/10">
          <div className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
          <span className="text-xs font-mono text-white/70">RAG MODEL ACTIVE</span>
        </div>
      </motion.div>

      {/* Chat Area */}
      <motion.div
        initial={{ opacity: 0, scale: 0.98 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ delay: 0.1 }}
        className="glass-panel rounded-2xl flex-1 flex flex-col overflow-hidden relative"
      >
        {/* Background Effect */}
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,rgba(16,185,129,0.03),transparent_70%)] pointer-events-none" />

        <div className="flex-1 overflow-y-auto p-6 space-y-6 custom-scrollbar relative z-10" ref={scrollRef}>
          {messages.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full text-center space-y-6">
              <div className="w-24 h-24 rounded-full bg-white/5 border border-white/10 flex items-center justify-center relative">
                <div className="absolute inset-0 rounded-full bg-emerald-500/20 animate-ping" />
                <Bot className="w-10 h-10 text-white" />
              </div>
              <div className="max-w-md space-y-2">
                <h3 className="text-xl font-bold text-white">Awaiting Input</h3>
                <p className="text-muted-foreground">
                  Ask questions about your collected data. The system will analyze the database and provide verified answers.
                </p>
              </div>
              <div className="grid grid-cols-2 gap-2 w-full max-w-lg">
                {['Summarize the latest products', 'Compare prices of laptops', 'Find highly rated movies', 'List all tech specs'].map((suggestion) => (
                  <button
                    key={suggestion}
                    onClick={() => setQuery(suggestion)}
                    className="p-3 rounded-xl bg-white/5 border border-white/10 text-sm text-white/70 hover:bg-white/10 hover:text-white hover:border-white/20 transition-all text-left"
                  >
                    "{suggestion}"
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((message, index) => (
              <MessageBubble key={index} message={message} />
            ))
          )}

          {isLoading && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              className="flex gap-4"
            >
              <div className="w-10 h-10 rounded-full bg-emerald-500/20 border border-emerald-500/30 flex items-center justify-center">
                <Bot className="w-5 h-5 text-emerald-400" />
              </div>
              <div className="bg-white/5 border border-white/10 rounded-2xl rounded-tl-none p-4 flex items-center gap-3">
                <Loader2 className="w-4 h-4 animate-spin text-emerald-400" />
                <span className="text-sm text-white/70 animate-pulse">Processing intelligence...</span>
              </div>
            </motion.div>
          )}
        </div>

        {/* Input Area */}
        <div className="p-4 border-t border-white/10 bg-black/20 backdrop-blur-md">
          <form onSubmit={handleSubmit} className="relative flex gap-3 max-w-4xl mx-auto">
            <div className="relative flex-1 group">
              <textarea
                placeholder="Enter your query..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    handleSubmit(e);
                  }
                }}
                disabled={isLoading}
                className="w-full bg-white/5 border border-white/10 rounded-xl py-3 pl-4 pr-12 text-white placeholder:text-muted-foreground/50 focus:outline-none focus:ring-2 focus:ring-white/20 focus:border-white/20 transition-all resize-none min-h-[50px] max-h-[120px]"
                rows={1}
              />
              <div className="absolute right-3 bottom-3 text-[10px] text-muted-foreground/50 font-mono hidden group-focus-within:block">
                PRESS ENTER
              </div>
            </div>
            <button
              type="submit"
              disabled={isLoading || !query.trim()}
              className="h-[50px] w-[50px] rounded-xl bg-white text-black flex items-center justify-center hover:bg-white/90 disabled:opacity-50 disabled:cursor-not-allowed transition-all shadow-lg hover:scale-105 active:scale-95"
            >
              <Send className="w-5 h-5 ml-0.5" />
            </button>
          </form>
        </div>
      </motion.div>
    </div>
  );
};

export default RAGQueryPage;