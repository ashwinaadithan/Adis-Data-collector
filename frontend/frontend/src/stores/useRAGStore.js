import { create } from 'zustand';

const useRAGStore = create((set) => ({
  // Chat history
  messages: [],
  
  // Current query
  currentQuery: '',
  
  // Loading state
  isLoading: false,
  
  // Search results
  searchResults: [],
  
  // Actions
  addMessage: (message) => set((state) => ({
    messages: [...state.messages, { ...message, timestamp: new Date().toISOString() }]
  })),
  
  setCurrentQuery: (query) => set({ currentQuery: query }),
  
  setLoading: (loading) => set({ isLoading: loading }),
  
  setSearchResults: (results) => set({ searchResults: results }),
  
  clearMessages: () => set({ messages: [] }),
  
  clearResults: () => set({ searchResults: [] }),
}));

export default useRAGStore;