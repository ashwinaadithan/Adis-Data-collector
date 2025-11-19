import { create } from 'zustand';

const useCollectionStore = create((set, get) => ({
  // Collection state
  taskId: null,
  query: '',
  context: 'general',
  requiredFields: [],
  maxRecords: 50,
  status: 'idle', // idle, running, complete, error
  
  // Agent states
  agents: {
    supervisor: { status: 'idle', message: '', progress: 0 },
    search: { status: 'idle', message: '', progress: 0, sourcesFound: 0 },
    verifier: { status: 'idle', message: '', progress: 0 },
    collector: { status: 'idle', message: '', progress: 0, recordsCollected: 0 },
    storage: { status: 'idle', message: '', progress: 0, avgConfidence: 0 },
    mcp: { status: 'idle', message: '', progress: 0 },
  },
  
  // Logs
  logs: [],
  
  // Agent Communications
  communications: [],
  
  // Sources
  sources: [],
  
  // Progress
  recordsCollected: 0,
  elapsedTime: 0,
  
  // Actions
  setTaskId: (taskId) => set({ taskId }),
  
  setQuery: (query) => set({ query }),
  
  setContext: (context) => set({ context }),
  
  setRequiredFields: (fields) => set({ requiredFields: fields }),
  
  setMaxRecords: (max) => set({ maxRecords: max }),
  
  setStatus: (status) => set({ status }),
  
  updateAgent: (agentName, data) => set((state) => ({
    agents: {
      ...state.agents,
      [agentName]: { ...state.agents[agentName], ...data }
    }
  })),
  
  addLog: (log) => set((state) => ({
    logs: [...state.logs, { ...log, timestamp: new Date().toISOString() }]
  })),
  
  addCommunication: (comm) => set((state) => ({
    communications: [...state.communications, { ...comm, timestamp: new Date().toISOString() }]
  })),
  
  clearLogs: () => set({ logs: [] }),
  
  clearCommunications: () => set({ communications: [] }),
  
  addSource: (source) => set((state) => ({
    sources: [...state.sources, source]
  })),
  
  setRecordsCollected: (count) => set({ recordsCollected: count }),
  
  setElapsedTime: (time) => set({ elapsedTime: time }),
  
  resetCollection: () => set({
    taskId: null,
    status: 'idle',
    agents: {
      supervisor: { status: 'idle', message: '', progress: 0 },
      search: { status: 'idle', message: '', progress: 0, sourcesFound: 0 },
      verifier: { status: 'idle', message: '', progress: 0 },
      collector: { status: 'idle', message: '', progress: 0, recordsCollected: 0 },
      storage: { status: 'idle', message: '', progress: 0, avgConfidence: 0 },
      mcp: { status: 'idle', message: '', progress: 0 },
    },
    logs: [],
    communications: [],
    sources: [],
    recordsCollected: 0,
    elapsedTime: 0,
  }),
}));

export default useCollectionStore;