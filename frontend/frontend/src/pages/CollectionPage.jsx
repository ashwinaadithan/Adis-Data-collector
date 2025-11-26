import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Play, Square, Search, Database, Layers, Loader2, Activity } from 'lucide-react';
import { collectionAPI } from '../lib/api';
import useCollectionStore from '../stores/useCollectionStore';
import { useWebSocket } from '../hooks/useWebSocket';
import { toast } from 'sonner';
import { AgentTimeline } from '../components/AgentTimeline';
import { LogsViewer } from '../components/LogsViewer';
import { ProgressBar } from '../components/ProgressBar';

const CONTEXT_OPTIONS = [
  'general', 'movies', 'products', 'books', 'news', 'tech', 'restaurants'
];

const FIELD_OPTIONS = [
  { id: 'name', label: 'Name' },
  { id: 'description', label: 'Description' },
  { id: 'price', label: 'Price' },
  { id: 'rating', label: 'Rating' },
  { id: 'category', label: 'Category' },
  { id: 'specs', label: 'Specifications' },
];

export const CollectionPage = () => {
  const {
    query, setQuery,
    context, setContext,
    requiredFields, setRequiredFields,
    maxRecords, setMaxRecords,
    status, setStatus,
    taskId, setTaskId,
    agents,
    logs,
    recordsCollected,
    elapsedTime, setElapsedTime,
    clearLogs,
    resetCollection,
  } = useCollectionStore();

  useWebSocket(taskId);
  const [isStarting, setIsStarting] = useState(false);

  useEffect(() => {
    let interval;
    if (status === 'running') {
      interval = setInterval(() => {
        setElapsedTime(prev => prev + 1);
      }, 1000);
    }
    return () => clearInterval(interval);
  }, [status, setElapsedTime]);

  const handleFieldToggle = (fieldId) => {
    setRequiredFields(
      requiredFields.includes(fieldId)
        ? requiredFields.filter(id => id !== fieldId)
        : [...requiredFields, fieldId]
    );
  };

  const handleStartCollection = async () => {
    if (!query.trim()) {
      toast.error('Please enter a search query');
      return;
    }
    if (requiredFields.length === 0) {
      toast.error('Please select at least one field');
      return;
    }

    setIsStarting(true);
    try {
      const response = await collectionAPI.startCollection({
        query,
        context,
        required_fields: requiredFields,
        max_records: maxRecords,
      });

      setTaskId(response.task_id);
      setStatus('running');
      toast.success('Collection started successfully!');
    } catch (error) {
      toast.error('Failed to start collection: ' + error.message);
      setStatus('error');
    } finally {
      setIsStarting(false);
    }
  };

  const handleStopCollection = () => {
    setStatus('idle');
    toast.info('Collection stopped');
  };

  const handleReset = () => {
    resetCollection();
    setQuery('');
    setRequiredFields([]);
    setMaxRecords(50);
  };

  return (
    <div className="space-y-6">
      {/* Main Control Panel */}
      <div className="glass-panel rounded-xl p-6 md:p-8">
        <div className="flex items-center justify-between mb-8">
          <div>
            <h2 className="text-xl font-semibold flex items-center gap-2">
              <Database className="w-5 h-5 text-primary" />
              New Collection Task
            </h2>
            <p className="text-sm text-muted-foreground mt-1">Configure parameters for the autonomous data agent.</p>
          </div>
          {status === 'running' && (
            <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/20">
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
              </span>
              <span className="text-xs font-medium text-emerald-500">ACTIVE</span>
            </div>
          )}
        </div>

        <div className="grid lg:grid-cols-3 gap-8">
          {/* Left Column: Query & Context */}
          <div className="space-y-6 lg:col-span-2">
            <div className="space-y-2">
              <label className="text-sm font-medium ml-1">Search Query</label>
              <div className="relative">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  disabled={status === 'running'}
                  className="w-full bg-background border border-input rounded-md py-2 pl-9 pr-4 text-sm focus:outline-none focus:ring-2 focus:ring-ring focus:border-input transition-all placeholder:text-muted-foreground"
                  placeholder="e.g., 'Latest smartphones under $1000'..."
                />
              </div>
            </div>

            <div className="grid sm:grid-cols-2 gap-6">
              <div className="space-y-2">
                <label className="text-sm font-medium ml-1">Context</label>
                <select
                  value={context}
                  onChange={(e) => setContext(e.target.value)}
                  disabled={status === 'running'}
                  className="w-full bg-background border border-input rounded-md p-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
                >
                  {CONTEXT_OPTIONS.map(opt => (
                    <option key={opt} value={opt}>{opt.charAt(0).toUpperCase() + opt.slice(1)}</option>
                  ))}
                </select>
              </div>

              <div className="space-y-2">
                <div className="flex justify-between items-center">
                  <label className="text-sm font-medium ml-1">Max Records</label>
                  <span className="text-xs font-mono text-muted-foreground">{maxRecords}</span>
                </div>
                <input
                  type="range"
                  min="10"
                  max="200"
                  step="10"
                  value={maxRecords}
                  onChange={(e) => setMaxRecords(parseInt(e.target.value))}
                  disabled={status === 'running'}
                  className="w-full h-2 bg-secondary rounded-lg appearance-none cursor-pointer accent-primary"
                />
              </div>
            </div>
          </div>

          {/* Right Column: Fields & Actions */}
          <div className="space-y-6">
            <div className="space-y-3">
              <label className="text-sm font-medium ml-1">Required Fields</label>
              <div className="grid grid-cols-2 gap-2">
                {FIELD_OPTIONS.map(field => (
                  <button
                    key={field.id}
                    onClick={() => !status && handleFieldToggle(field.id)}
                    disabled={status === 'running'}
                    className={`px-3 py-2 rounded-md text-xs font-medium transition-all border ${requiredFields.includes(field.id)
                      ? 'bg-primary text-primary-foreground border-primary'
                      : 'bg-background text-muted-foreground border-input hover:bg-secondary hover:text-foreground'
                      }`}
                  >
                    {field.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="pt-2 space-y-3">
              {status !== 'running' ? (
                <button
                  onClick={handleStartCollection}
                  disabled={isStarting}
                  className="w-full cmd-button h-10 gap-2"
                >
                  {isStarting ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <Play className="w-4 h-4 fill-current" />
                  )}
                  {isStarting ? 'Starting...' : 'Start Collection'}
                </button>
              ) : (
                <button
                  onClick={handleStopCollection}
                  className="w-full h-10 rounded-md bg-destructive/10 text-destructive border border-destructive/20 hover:bg-destructive/20 flex items-center justify-center gap-2 text-sm font-medium transition-all"
                >
                  <Square className="w-4 h-4 fill-current" />
                  Stop Collection
                </button>
              )}

              {status !== 'running' && (
                <button
                  onClick={handleReset}
                  className="w-full py-2 text-xs text-muted-foreground hover:text-foreground transition-colors"
                >
                  Reset to Defaults
                </button>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Live Progress Section */}
      <AnimatePresence>
        {status === 'running' && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="space-y-6 overflow-hidden"
          >
            <div className="glass-panel rounded-xl p-6">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-sm font-medium flex items-center gap-2">
                  <Layers className="w-4 h-4 text-blue-500" />
                  Progress
                </h3>
                <span className="font-mono text-xs text-muted-foreground">{recordsCollected} / {maxRecords}</span>
              </div>
              <ProgressBar current={recordsCollected} max={maxRecords} elapsedTime={elapsedTime} />
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Agent Timeline & Logs */}
      <AnimatePresence>
        {taskId && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.2 }}
            className="grid lg:grid-cols-2 gap-6"
          >
            <div className="glass-panel rounded-xl p-6 min-h-[400px]">
              <h3 className="text-sm font-medium mb-6 flex items-center gap-2">
                <Activity className="w-4 h-4 text-purple-500" />
                Activity Timeline
              </h3>
              <AgentTimeline agents={agents} />
            </div>
            <div className="glass-panel rounded-xl p-6 min-h-[400px] flex flex-col">
              <LogsViewer logs={logs} onClear={clearLogs} />
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

export default CollectionPage;