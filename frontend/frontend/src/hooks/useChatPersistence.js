import { useEffect, useCallback } from 'react';

/**
 * Custom hook for managing chat message persistence in localStorage
 * Each chat session gets its own storage key for isolated data
 */
export const useChatPersistence = (chatId, messages, setMessages) => {
    // Generate a unique storage key for this chat
    const getStorageKey = useCallback((id) => {
        return `chat_messages_${id}`;
    }, []);

    // Storage key for session titles
    const getTitleStorageKey = useCallback((id) => {
        return `chat_title_${id}`;
    }, []);

    // Save messages to localStorage
    const saveMessages = useCallback((id, msgs) => {
        if (!id || id === 'new' || id === 'undefined' || id === 'null') {
            return;
        }
        
        try {
            const dataToSave = {
                messages: msgs,
                lastUpdated: new Date().toISOString(),
                chatId: id
            };
            localStorage.setItem(getStorageKey(id), JSON.stringify(dataToSave));
            
            // Emit custom event to notify SessionLayout
            window.dispatchEvent(new CustomEvent('chatSessionUpdated', { 
                detail: { sessionId: id, messageCount: msgs.length } 
            }));
        } catch (error) {
            console.error('Failed to save messages to localStorage:', error);
        }
    }, [getStorageKey]);

    // Load messages from localStorage
    const loadMessages = useCallback((id) => {
        if (!id || id === 'new' || id === 'undefined' || id === 'null') {
            return null;
        }

        try {
            const stored = localStorage.getItem(getStorageKey(id));
            if (!stored) return null;

            const data = JSON.parse(stored);
            // Verify the chatId matches to prevent data leakage
            if (data.chatId === id && Array.isArray(data.messages)) {
                return data.messages;
            }
            return null;
        } catch (error) {
            console.error('Failed to load messages from localStorage:', error);
            return null;
        }
    }, [getStorageKey]);

    // Clear messages for a specific chat
    const clearMessages = useCallback((id) => {
        if (!id) return;
        try {
            localStorage.removeItem(getStorageKey(id));
        } catch (error) {
            console.error('Failed to clear messages from localStorage:', error);
        }
    }, [getStorageKey]);

    // Save chat title
    const saveTitle = useCallback((id, title) => {
        if (!id || id === 'new' || id === 'undefined' || id === 'null') {
            return;
        }
        
        try {
            localStorage.setItem(getTitleStorageKey(id), title);
            
            // Emit custom event to notify SessionLayout
            window.dispatchEvent(new CustomEvent('chatSessionUpdated', { 
                detail: { sessionId: id, title } 
            }));
        } catch (error) {
            console.error('Failed to save title to localStorage:', error);
        }
    }, [getTitleStorageKey]);

    // Load chat title
    const loadTitle = useCallback((id) => {
        if (!id || id === 'new' || id === 'undefined' || id === 'null') {
            return null;
        }

        try {
            return localStorage.getItem(getTitleStorageKey(id));
        } catch (error) {
            console.error('Failed to load title from localStorage:', error);
            return null;
        }
    }, [getTitleStorageKey]);

    // Get all chat IDs from localStorage
    const getAllChatIds = useCallback(() => {
        const chatIds = [];
        try {
            for (let i = 0; i < localStorage.length; i++) {
                const key = localStorage.key(i);
                if (key && key.startsWith('chat_messages_')) {
                    const id = key.replace('chat_messages_', '');
                    // Skip special IDs
                    if (id !== 'new' && id !== 'undefined' && id !== 'null' && id !== 'rag-chat-main') {
                        chatIds.push(id);
                    }
                }
            }
        } catch (error) {
            console.error('Failed to get chat IDs:', error);
        }
        return chatIds;
    }, []);

    // Get all sessions with metadata
    const getAllSessions = useCallback(() => {
        const sessions = [];
        try {
            const chatIds = getAllChatIds();
            
            for (const id of chatIds) {
                const messages = loadMessages(id);
                const title = loadTitle(id);
                const data = localStorage.getItem(getStorageKey(id));
                
                if (data) {
                    const parsed = JSON.parse(data);
                    sessions.push({
                        id,
                        title: title || 'Untitled Chat',
                        messageCount: messages?.length || 0,
                        lastUpdated: parsed.lastUpdated || null,
                        hasData: messages && messages.length > 0
                    });
                }
            }
            
            // Sort by last updated
            sessions.sort((a, b) => {
                if (!a.lastUpdated) return 1;
                if (!b.lastUpdated) return -1;
                return new Date(b.lastUpdated) - new Date(a.lastUpdated);
            });
        } catch (error) {
            console.error('Failed to get all sessions:', error);
        }
        return sessions;
    }, [getAllChatIds, loadMessages, loadTitle, getStorageKey]);

    // Clear all chat data (for debugging/reset)
    const clearAllChats = useCallback(() => {
        try {
            const chatIds = getAllChatIds();
            for (const id of chatIds) {
                clearMessages(id);
                localStorage.removeItem(getTitleStorageKey(id));
            }
            
            // Emit event to notify UI
            window.dispatchEvent(new CustomEvent('chatSessionUpdated', { 
                detail: { action: 'clearAll' } 
            }));
        } catch (error) {
            console.error('Failed to clear all chats:', error);
        }
    }, [getAllChatIds, clearMessages, getTitleStorageKey]);

    // Generate title from first user message
    const generateTitleFromMessages = useCallback((msgs) => {
        if (!msgs || msgs.length === 0) return null;
        
        // Find first user message
        const firstUserMsg = msgs.find(m => m.role === 'user');
        if (!firstUserMsg || !firstUserMsg.content) return null;
        
        // Clean up the content
        let content = firstUserMsg.content.trim();
        
        // Truncate to reasonable length with smart word boundary
        if (content.length > 50) {
            // Try to cut at a word boundary
            const truncated = content.substring(0, 47);
            const lastSpace = truncated.lastIndexOf(' ');
            if (lastSpace > 30) {
                return truncated.substring(0, lastSpace) + '...';
            }
            return truncated + '...';
        }
        return content;
    }, []);

    // Auto-generate and save title when first message is sent
    useEffect(() => {
        if (chatId && messages.length > 0 && chatId !== 'new' && chatId !== 'undefined' && chatId !== 'null') {
            const existingTitle = loadTitle(chatId);
            
            // Only generate title if we don't have one or it's the default
            if (!existingTitle || existingTitle === 'New Chat' || existingTitle.startsWith('Session ')) {
                const newTitle = generateTitleFromMessages(messages);
                if (newTitle) {
                    saveTitle(chatId, newTitle);
                }
            }
        }
    }, [chatId, messages.length]); // Only check when message count changes

    // Save messages whenever they change (but not when chatId changes or is null)
    useEffect(() => {
        // Only auto-save if we have a valid chatId and it's not null/undefined
        // chatId will be null during session switches to prevent cross-contamination
        if (chatId && chatId !== 'new' && chatId !== 'undefined' && chatId !== 'null' && messages.length > 0) {
            // Additional safety: verify all messages belong to this session or have no sessionId tag
            const allBelongToSession = messages.every(msg => 
                !msg.sessionId || msg.sessionId === chatId
            );
            
            if (allBelongToSession) {
                saveMessages(chatId, messages);
            } else {
                console.warn('Prevented saving messages that belong to a different session');
            }
        }
    }, [messages, chatId, saveMessages]);

    return {
        saveMessages,
        loadMessages,
        clearMessages,
        getAllChatIds,
        getAllSessions,
        clearAllChats,
        getStorageKey,
        saveTitle,
        loadTitle,
        generateTitleFromMessages
    };
};

export default useChatPersistence;

