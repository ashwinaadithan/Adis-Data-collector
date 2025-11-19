import { create } from 'zustand';

const useConfigStore = create((set) => ({
      // LLM Configuration
      llmConfig: {
        provider: 'custom',
        endpoint: 'http://3.25.79.227:8080/completion',
        temperature: 0.7,
        maxTokens: 1000,
      },
      
      // Embedding Configuration
      embeddingConfig: {
        provider: 'fastembed',
        model: 'BAAI/bge-small-en-v1.5',
        hybridSearch: true,
        denseWeight: 0.7,
        sparseWeight: 0.3,
      },
      
      // Database Configuration
      dbConfig: {
        neonUrl: '',
        milvusUrl: '',
      },
      
      // Actions
      setLLMConfig: (config) => set((state) => ({
        llmConfig: { ...state.llmConfig, ...config }
      })),
      
      setEmbeddingConfig: (config) => set((state) => ({
        embeddingConfig: { ...state.embeddingConfig, ...config }
      })),
      
      setDBConfig: (config) => set((state) => ({
        dbConfig: { ...state.dbConfig, ...config }
      })),
      
      resetConfig: () => set({
        llmConfig: {
          provider: 'custom',
          endpoint: '',
          temperature: 0.7,
          maxTokens: 1000,
        },
        embeddingConfig: {
          provider: 'fastembed',
          model: 'BAAI/bge-small-en-v1.5',
          hybridSearch: true,
          denseWeight: 0.7,
          sparseWeight: 0.3,
        },
        dbConfig: {
          neonUrl: '',
          milvusUrl: '',
        },
      }),
    }));

export default useConfigStore;