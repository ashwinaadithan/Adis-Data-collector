import React, { useState, useEffect } from 'react';
import { Save, Database, Sparkles, Server, Check, X, Download, Upload, MessageSquare, Trash2 } from 'lucide-react';
import { configAPI } from '../lib/api';
import { toast } from 'sonner';
import { useChatPersistence } from '../hooks/useChatPersistence';

export default function SettingsPage() {
  const [config, setConfig] = useState({
    llm: {
      provider: 'ec2',
      endpoint: '',
      apiKey: '',
      model: 'gpt-4',
      temperature: 0.7,
      maxTokens: 2000
    },
    embedding: {
      provider: 'fastembed',
      model: 'BAAI/bge-base-en-v1.5',
      apiKey: '',
      hybridSearch: true,
      denseWeight: 0.7,
      sparseWeight: 0.3
    },
    database: {
      neonUrl: '',
      milvusUrl: 'http://localhost:19530',
      milvusToken: ''
    }
  });

  const [isSaving, setIsSaving] = useState(false);
  const [activeTab, setActiveTab] = useState('llm');
  const [chatSessions, setChatSessions] = useState([]);
  
  // Use the persistence hook (pass dummy values for non-chat-specific functions)
  const { getAllSessions, clearAllChats, clearMessages } = useChatPersistence(null, [], () => {});

  useEffect(() => {
    loadConfig();
    loadChatSessions();
  }, []);
  
  const loadChatSessions = () => {
    const sessions = getAllSessions();
    setChatSessions(sessions);
  };
  
  const handleExportAllChats = () => {
    try {
      const sessions = getAllSessions();
      const exportData = {
        version: '1.0',
        exportDate: new Date().toISOString(),
        sessions: sessions.map(session => {
          const messagesKey = `chat_messages_${session.id}`;
          const titleKey = `chat_title_${session.id}`;
          return {
            id: session.id,
            title: localStorage.getItem(titleKey),
            messages: JSON.parse(localStorage.getItem(messagesKey) || '{}'),
            lastUpdated: session.lastUpdated
          };
        })
      };
      
      const blob = new Blob([JSON.stringify(exportData, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `adis-chat-history-${new Date().toISOString().split('T')[0]}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      
      toast.success('Chat history exported successfully');
    } catch (error) {
      console.error('Export failed:', error);
      toast.error('Failed to export chat history');
    }
  };
  
  const handleImportChats = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    
    const reader = new FileReader();
    reader.onload = (e) => {
      try {
        const importData = JSON.parse(e.target?.result);
        
        if (!importData.sessions || !Array.isArray(importData.sessions)) {
          throw new Error('Invalid import file format');
        }
        
        let imported = 0;
        for (const session of importData.sessions) {
          if (session.id && session.messages) {
            localStorage.setItem(`chat_messages_${session.id}`, JSON.stringify(session.messages));
            if (session.title) {
              localStorage.setItem(`chat_title_${session.id}`, session.title);
            }
            imported++;
          }
        }
        
        loadChatSessions();
        window.dispatchEvent(new CustomEvent('chatSessionUpdated'));
        toast.success(`Imported ${imported} chat session(s)`);
      } catch (error) {
        console.error('Import failed:', error);
        toast.error('Failed to import chat history');
      }
    };
    reader.readAsText(file);
    
    // Reset input
    event.target.value = '';
  };
  
  const handleDeleteSession = (sessionId) => {
    if (!window.confirm('Delete this chat session? This cannot be undone.')) {
      return;
    }
    
    try {
      clearMessages(sessionId);
      localStorage.removeItem(`chat_title_${sessionId}`);
      loadChatSessions();
      window.dispatchEvent(new CustomEvent('chatSessionUpdated'));
      toast.success('Session deleted');
    } catch (error) {
      console.error('Delete failed:', error);
      toast.error('Failed to delete session');
    }
  };
  
  const handleClearAllChats = () => {
    if (!window.confirm('Delete ALL chat sessions? This cannot be undone!')) {
      return;
    }
    
    try {
      clearAllChats();
      setChatSessions([]);
      toast.success('All chat sessions cleared');
    } catch (error) {
      console.error('Clear all failed:', error);
      toast.error('Failed to clear all sessions');
    }
  };

  const loadConfig = async () => {
    try {
      const data = await configAPI.getConfig();
      setConfig(data);
    } catch (error) {
      console.error('Failed to load config:', error);
    }
  };

  const handleSave = async () => {
    setIsSaving(true);
    try {
      await configAPI.saveConfig(config);
      toast.success('Settings saved successfully');
    } catch (error) {
      toast.error('Failed to save settings');
    } finally {
      setIsSaving(false);
    }
  };

  const handleTest = async (type) => {
    try {
      let result;
      if (type === 'llm') {
        result = await configAPI.testLLM(config.llm);
      } else if (type === 'embedding') {
        result = await configAPI.testEmbedding(config.embedding);
      } else if (type === 'neondb') {
        result = await configAPI.testNeonDB(config.database);
      } else if (type === 'milvus') {
        result = await configAPI.testMilvus(config.database);
      }

      if (result.status === 'success') {
        toast.success(result.message);
      } else {
        toast.error(result.message);
      }
    } catch (error) {
      toast.error(`Test failed: ${error.message}`);
    }
  };

  const updateConfig = (section, field, value) => {
    setConfig(prev => ({
      ...prev,
      [section]: {
        ...prev[section],
        [field]: value
      }
    }));
  };

  return (
    <div className="flex flex-col h-full bg-black text-white">
      {/* Header */}
      <div className="p-6 border-b border-zinc-800">
        <h1 className="text-2xl font-bold">Settings</h1>
        <p className="text-sm text-zinc-400 mt-1">Configure your ADIS system</p>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto p-6">
        <div className="max-w-4xl mx-auto">
          {/* Tabs */}
          <div className="flex gap-2 mb-6 border-b border-zinc-800">
            <button
              onClick={() => setActiveTab('llm')}
              className={`px-4 py-2 text-sm font-medium transition-colors border-b-2 ${activeTab === 'llm'
                  ? 'border-white text-white'
                  : 'border-transparent text-zinc-400 hover:text-white'
                }`}
            >
              <div className="flex items-center gap-2">
                <Sparkles size={16} />
                <span>LLM</span>
              </div>
            </button>
            <button
              onClick={() => setActiveTab('embedding')}
              className={`px-4 py-2 text-sm font-medium transition-colors border-b-2 ${activeTab === 'embedding'
                  ? 'border-white text-white'
                  : 'border-transparent text-zinc-400 hover:text-white'
                }`}
            >
              <div className="flex items-center gap-2">
                <Server size={16} />
                <span>Embedding</span>
              </div>
            </button>
            <button
              onClick={() => setActiveTab('database')}
              className={`px-4 py-2 text-sm font-medium transition-colors border-b-2 ${activeTab === 'database'
                  ? 'border-white text-white'
                  : 'border-transparent text-zinc-400 hover:text-white'
                }`}
            >
              <div className="flex items-center gap-2">
                <Database size={16} />
                <span>Database</span>
              </div>
            </button>
            <button
              onClick={() => { setActiveTab('chats'); loadChatSessions(); }}
              className={`px-4 py-2 text-sm font-medium transition-colors border-b-2 ${activeTab === 'chats'
                  ? 'border-white text-white'
                  : 'border-transparent text-zinc-400 hover:text-white'
                }`}
            >
              <div className="flex items-center gap-2">
                <MessageSquare size={16} />
                <span>Chat History</span>
              </div>
            </button>
          </div>

          {/* LLM Settings */}
          {activeTab === 'llm' && (
            <div className="space-y-6">
              <div className="bg-zinc-900 rounded-lg p-6 border border-zinc-800">
                <h3 className="text-lg font-semibold mb-4">LLM Configuration</h3>

                <div className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium mb-2">Provider</label>
                    <select
                      value={config.llm.provider}
                      onChange={(e) => updateConfig('llm', 'provider', e.target.value)}
                      className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                    >
                      <option value="ec2">EC2 (Self-hosted)</option>
                      <option value="openai">OpenAI</option>
                      <option value="anthropic">Anthropic</option>
                      <option value="local">Local (Ollama)</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-2">Endpoint URL</label>
                    <input
                      type="text"
                      value={config.llm.endpoint}
                      onChange={(e) => updateConfig('llm', 'endpoint', e.target.value)}
                      placeholder="http://your-llm-endpoint:8000"
                      className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-2">API Key (if required)</label>
                    <input
                      type="password"
                      value={config.llm.apiKey}
                      onChange={(e) => updateConfig('llm', 'apiKey', e.target.value)}
                      placeholder="sk-..."
                      className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-2">Model</label>
                    <input
                      type="text"
                      value={config.llm.model}
                      onChange={(e) => updateConfig('llm', 'model', e.target.value)}
                      placeholder="gpt-4"
                      className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                    />
                  </div>

                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="block text-sm font-medium mb-2">Temperature</label>
                      <input
                        type="number"
                        step="0.1"
                        min="0"
                        max="2"
                        value={config.llm.temperature}
                        onChange={(e) => updateConfig('llm', 'temperature', parseFloat(e.target.value))}
                        className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                      />
                    </div>
                    <div>
                      <label className="block text-sm font-medium mb-2">Max Tokens</label>
                      <input
                        type="number"
                        value={config.llm.maxTokens}
                        onChange={(e) => updateConfig('llm', 'maxTokens', parseInt(e.target.value))}
                        className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                      />
                    </div>
                  </div>

                  <button
                    onClick={() => handleTest('llm')}
                    className="w-full bg-zinc-800 hover:bg-zinc-700 text-white rounded-md px-4 py-2 text-sm transition-colors"
                  >
                    Test Connection
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Embedding Settings */}
          {activeTab === 'embedding' && (
            <div className="space-y-6">
              <div className="bg-zinc-900 rounded-lg p-6 border border-zinc-800">
                <h3 className="text-lg font-semibold mb-4">Embedding Configuration</h3>

                <div className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium mb-2">Provider</label>
                    <select
                      value={config.embedding.provider}
                      onChange={(e) => updateConfig('embedding', 'provider', e.target.value)}
                      className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                    >
                      <option value="fastembed">FastEmbed (Local)</option>
                      <option value="openai">OpenAI</option>
                      <option value="cohere">Cohere</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-2">Model Name</label>
                    <input
                      type="text"
                      value={config.embedding.model}
                      onChange={(e) => updateConfig('embedding', 'model', e.target.value)}
                      placeholder="BAAI/bge-base-en-v1.5"
                      className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-2">API Key (if required)</label>
                    <input
                      type="password"
                      value={config.embedding.apiKey}
                      onChange={(e) => updateConfig('embedding', 'apiKey', e.target.value)}
                      className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                    />
                  </div>

                  <div className="flex items-center justify-between p-3 bg-zinc-800 rounded-md">
                    <span className="text-sm">Hybrid Search</span>
                    <button
                      onClick={() => updateConfig('embedding', 'hybridSearch', !config.embedding.hybridSearch)}
                      className={`w-12 h-6 rounded-full transition-colors ${config.embedding.hybridSearch ? 'bg-white' : 'bg-zinc-600'
                        }`}
                    >
                      <div className={`w-5 h-5 rounded-full bg-black transition-transform ${config.embedding.hybridSearch ? 'translate-x-6' : 'translate-x-1'
                        }`} />
                    </button>
                  </div>

                  {config.embedding.hybridSearch && (
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="block text-sm font-medium mb-2">Dense Weight</label>
                        <input
                          type="number"
                          step="0.1"
                          min="0"
                          max="1"
                          value={config.embedding.denseWeight}
                          onChange={(e) => updateConfig('embedding', 'denseWeight', parseFloat(e.target.value))}
                          className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                        />
                      </div>
                      <div>
                        <label className="block text-sm font-medium mb-2">Sparse Weight</label>
                        <input
                          type="number"
                          step="0.1"
                          min="0"
                          max="1"
                          value={config.embedding.sparseWeight}
                          onChange={(e) => updateConfig('embedding', 'sparseWeight', parseFloat(e.target.value))}
                          className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                        />
                      </div>
                    </div>
                  )}

                  <button
                    onClick={() => handleTest('embedding')}
                    className="w-full bg-zinc-800 hover:bg-zinc-700 text-white rounded-md px-4 py-2 text-sm transition-colors"
                  >
                    Test Embedding
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Database Settings */}
          {activeTab === 'database' && (
            <div className="space-y-6">
              <div className="bg-zinc-900 rounded-lg p-6 border border-zinc-800">
                <h3 className="text-lg font-semibold mb-4">NeonDB (PostgreSQL)</h3>

                <div className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium mb-2">Connection URL</label>
                    <input
                      type="password"
                      value={config.database.neonUrl}
                      onChange={(e) => updateConfig('database', 'neonUrl', e.target.value)}
                      placeholder="postgresql://user:pass@host/db"
                      className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                    />
                  </div>

                  <button
                    onClick={() => handleTest('neondb')}
                    className="w-full bg-zinc-800 hover:bg-zinc-700 text-white rounded-md px-4 py-2 text-sm transition-colors"
                  >
                    Test NeonDB Connection
                  </button>
                </div>
              </div>

              <div className="bg-zinc-900 rounded-lg p-6 border border-zinc-800">
                <h3 className="text-lg font-semibold mb-4">Milvus (Vector DB)</h3>

                <div className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium mb-2">Milvus URL</label>
                    <input
                      type="text"
                      value={config.database.milvusUrl}
                      onChange={(e) => updateConfig('database', 'milvusUrl', e.target.value)}
                      placeholder="http://localhost:19530"
                      className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-2">Token (if required)</label>
                    <input
                      type="password"
                      value={config.database.milvusToken}
                      onChange={(e) => updateConfig('database', 'milvusToken', e.target.value)}
                      className="w-full bg-zinc-800 border border-zinc-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-zinc-600"
                    />
                  </div>

                  <button
                    onClick={() => handleTest('milvus')}
                    className="w-full bg-zinc-800 hover:bg-zinc-700 text-white rounded-md px-4 py-2 text-sm transition-colors"
                  >
                    Test Milvus Connection
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Chat History Management */}
          {activeTab === 'chats' && (
            <div className="space-y-6">
              <div className="bg-zinc-900 rounded-lg p-6 border border-zinc-800">
                <h3 className="text-lg font-semibold mb-4">Chat Session Management</h3>
                
                <div className="space-y-4">
                  <div className="flex items-center justify-between p-3 bg-zinc-800 rounded-md">
                    <div>
                      <p className="text-sm font-medium">Total Sessions</p>
                      <p className="text-2xl font-bold mt-1">{chatSessions.length}</p>
                    </div>
                    <MessageSquare size={32} className="text-zinc-600" />
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <button
                      onClick={handleExportAllChats}
                      className="flex items-center justify-center gap-2 bg-zinc-800 hover:bg-zinc-700 text-white rounded-md px-4 py-2.5 text-sm transition-colors"
                    >
                      <Download size={16} />
                      <span>Export All</span>
                    </button>
                    
                    <label className="flex items-center justify-center gap-2 bg-zinc-800 hover:bg-zinc-700 text-white rounded-md px-4 py-2.5 text-sm transition-colors cursor-pointer">
                      <Upload size={16} />
                      <span>Import</span>
                      <input
                        type="file"
                        accept=".json"
                        onChange={handleImportChats}
                        className="hidden"
                      />
                    </label>
                  </div>

                  <button
                    onClick={handleClearAllChats}
                    className="w-full flex items-center justify-center gap-2 bg-red-500/10 hover:bg-red-500/20 text-red-400 rounded-md px-4 py-2.5 text-sm transition-colors border border-red-500/20"
                  >
                    <Trash2 size={16} />
                    <span>Clear All Sessions</span>
                  </button>
                </div>
              </div>

              <div className="bg-zinc-900 rounded-lg p-6 border border-zinc-800">
                <h3 className="text-lg font-semibold mb-4">Recent Sessions</h3>
                
                <div className="space-y-2 max-h-96 overflow-y-auto">
                  {chatSessions.length === 0 ? (
                    <p className="text-sm text-zinc-500 text-center py-8">No chat sessions found</p>
                  ) : (
                    chatSessions.map((session) => (
                      <div
                        key={session.id}
                        className="flex items-center justify-between p-3 bg-zinc-800 rounded-md hover:bg-zinc-750 transition-colors"
                      >
                        <div className="flex-1 min-w-0">
                          <p className="text-sm font-medium truncate">{session.title}</p>
                          <div className="flex items-center gap-3 mt-1">
                            <span className="text-xs text-zinc-500">
                              {session.messageCount} message{session.messageCount !== 1 ? 's' : ''}
                            </span>
                            {session.lastUpdated && (
                              <span className="text-xs text-zinc-600">
                                {new Date(session.lastUpdated).toLocaleDateString()}
                              </span>
                            )}
                          </div>
                        </div>
                        <button
                          onClick={() => handleDeleteSession(session.id)}
                          className="ml-3 p-2 hover:bg-red-500/20 rounded text-red-400 hover:text-red-300 transition-colors"
                          title="Delete session"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Footer */}
      <div className="p-4 border-t border-zinc-800">
        <div className="max-w-4xl mx-auto">
          <button
            onClick={handleSave}
            disabled={isSaving}
            className="w-full bg-white text-black hover:bg-zinc-200 disabled:opacity-50 rounded-md px-4 py-2.5 font-medium transition-colors flex items-center justify-center gap-2"
          >
            <Save size={18} />
            <span>{isSaving ? 'Saving...' : 'Save Changes'}</span>
          </button>
        </div>
      </div>
    </div>
  );
}