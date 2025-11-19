import React, { useState, useRef, useEffect } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card';
import { Button } from '../components/ui/button';
import { Textarea } from '../components/ui/textarea';
import { Badge } from '../components/ui/badge';
import { ScrollArea } from '../components/ui/scroll-area';
import { Send, Bot, User, Loader2 } from 'lucide-react';
import { ragAPI } from '../lib/api';
import useRAGStore from '../stores/useRAGStore';
import { ConfidenceBadge } from '../components/ConfidenceBadge';
import { toast } from 'sonner';
import ReactMarkdown from 'react-markdown';
import { motion } from 'framer-motion';

const MessageBubble = ({ message }) => {
  const isUser = message.role === 'user';
  
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className={`flex gap-3 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}
    >
      <div className={`w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0 ${
        isUser ? 'bg-primary' : 'bg-secondary'
      }`}>
        {isUser ? <User className="w-4 h-4" /> : <Bot className="w-4 h-4" />}
      </div>
      
      <div className={`flex-1 max-w-[80%] ${isUser ? 'flex justify-end' : ''}`}>
        <div className={`rounded-lg p-4 ${
          isUser ? 'bg-primary text-primary-foreground' : 'bg-card border border-border'
        }`}>
          {isUser ? (
            <p className="text-sm">{message.content}</p>
          ) : (
            <div className="prose prose-sm dark:prose-invert max-w-none">
              <ReactMarkdown>{message.content}</ReactMarkdown>
            </div>
          )}
          
          {message.sources && message.sources.length > 0 && (
            <div className="mt-3 pt-3 border-t border-border/50">
              <p className="text-xs font-semibold mb-2">Sources:</p>
              <div className="space-y-1">
                {message.sources.map((source, idx) => (
                  <div key={idx} className="flex items-center gap-2 text-xs">
                    <ConfidenceBadge confidence={source.confidence} />
                    <span className="text-muted-foreground truncate">{source.name}</span>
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
    <div className="h-[calc(100vh-12rem)] flex flex-col">
      <Card className="flex-1 flex flex-col">
        <CardHeader>
          <CardTitle className="font-heading">RAG Query Interface</CardTitle>
          <p className="text-sm text-muted-foreground">
            Ask questions about your collected data
          </p>
        </CardHeader>
        
        <CardContent className="flex-1 flex flex-col overflow-hidden">
          {/* Messages */}
          <ScrollArea className="flex-1 pr-4 custom-scrollbar" ref={scrollRef}>
            <div className="space-y-4">
              {messages.length === 0 ? (
                <div className="flex flex-col items-center justify-center h-64 text-center">
                  <Bot className="w-16 h-16 text-primary mb-4" />
                  <h3 className="text-lg font-semibold mb-2">Start a Conversation</h3>
                  <p className="text-sm text-muted-foreground max-w-md">
                    Ask questions about your collected data. I'll search through your database and provide accurate answers with source attribution.
                  </p>
                </div>
              ) : (
                messages.map((message, index) => (
                  <MessageBubble key={index} message={message} />
                ))
              )}
              
              {isLoading && (
                <div className="flex gap-3">
                  <div className="w-8 h-8 rounded-lg bg-secondary flex items-center justify-center">
                    <Bot className="w-4 h-4" />
                  </div>
                  <div className="bg-card border border-border rounded-lg p-4">
                    <Loader2 className="w-5 h-5 animate-spin text-primary" />
                  </div>
                </div>
              )}
            </div>
          </ScrollArea>
          
          {/* Input */}
          <form onSubmit={handleSubmit} className="mt-4 flex gap-2">
            <Textarea
              placeholder="Ask a question about your data..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  handleSubmit(e);
                }
              }}
              disabled={isLoading}
              className="min-h-[60px] max-h-[120px]"
            />
            <Button type="submit" disabled={isLoading || !query.trim()} size="lg">
              <Send className="w-4 h-4" />
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
};

export default RAGQueryPage;