import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Badge } from '../components/ui/badge';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/ui/tabs';
import { CheckCircle2, XCircle, Activity, Server, Code2, Link2, RefreshCw } from 'lucide-react';
import { mcpAPI } from '../lib/api';
import { toast } from 'sonner';

export const MCPPage = () => {
  const [status, setStatus] = useState(null);
  const [endpoints, setEndpoints] = useState([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    fetchServerInfo();
  }, []);

  const fetchServerInfo = async () => {
    setIsLoading(true);
    try {
      const [statusData, endpointsData] = await Promise.all([
        mcpAPI.getStatus(),
        mcpAPI.getEndpoints(),
      ]);
      setStatus(statusData);
      setEndpoints(endpointsData);
    } catch (error) {
      toast.error('Failed to fetch server info: ' + error.message);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="space-y-8">
      <motion.div
        initial={{ opacity: 0, y: -20 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex justify-between items-center"
      >
        <div>
          <h1 className="text-3xl font-bold text-white flex items-center gap-3">
            <Server className="w-8 h-8 text-purple-400" />
            MCP Bridge
          </h1>
          <p className="text-muted-foreground mt-1">Manage Model Context Protocol server and endpoints.</p>
        </div>
        <button
          onClick={fetchServerInfo}
          disabled={isLoading}
          className="cmd-button-secondary px-4 py-2 rounded-lg flex items-center gap-2"
        >
          <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
          {isLoading ? 'Syncing...' : 'Sync Status'}
        </button>
      </motion.div>

      {/* Server Status */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.1 }}
        className="glass-panel rounded-xl p-6"
      >
        <h3 className="text-lg font-medium text-white mb-6 flex items-center gap-2">
          <Activity className="w-5 h-5 text-purple-400" />
          System Status
        </h3>

        {status ? (
          <div className="grid md:grid-cols-3 gap-6">
            <div className="space-y-2">
              <p className="text-sm text-muted-foreground uppercase tracking-wider font-mono">Operational State</p>
              <div className="flex items-center gap-3">
                <div className={`w-3 h-3 rounded-full ${status.running ? 'bg-emerald-500 shadow-[0_0_10px_rgba(16,185,129,0.5)]' : 'bg-red-500'}`} />
                <span className={`text-lg font-medium ${status.running ? 'text-white' : 'text-red-400'}`}>
                  {status.running ? 'Online' : 'Offline'}
                </span>
              </div>
            </div>

            <div className="space-y-2">
              <p className="text-sm text-muted-foreground uppercase tracking-wider font-mono">Network Endpoint</p>
              <code className="text-sm bg-black/40 border border-white/10 px-3 py-1.5 rounded text-purple-300 font-mono block w-fit">
                {status.endpoint || 'localhost:8000'}
              </code>
            </div>

            <div className="space-y-2">
              <p className="text-sm text-muted-foreground uppercase tracking-wider font-mono">Uptime Metrics</p>
              <p className="text-lg font-medium text-white font-mono">{status.uptime || '00:00:00'}</p>
            </div>
          </div>
        ) : (
          <div className="flex items-center justify-center h-32">
            <Activity className="w-8 h-8 animate-pulse text-purple-500" />
          </div>
        )}
      </motion.div>

      {/* Endpoints */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.2 }}
        className="glass-panel rounded-xl p-6"
      >
        <div className="mb-6">
          <h3 className="text-lg font-medium text-white flex items-center gap-2">
            <Link2 className="w-5 h-5 text-blue-400" />
            API Gateway
          </h3>
          <p className="text-sm text-muted-foreground mt-1">Available endpoints for external LLM integration</p>
        </div>

        <Tabs defaultValue="collection" className="w-full">
          <TabsList className="bg-white/5 border border-white/10 p-1 rounded-lg w-full max-w-md mb-6">
            <TabsTrigger value="collection" className="data-[state=active]:bg-white/10 data-[state=active]:text-white text-muted-foreground">Collection</TabsTrigger>
            <TabsTrigger value="rag" className="data-[state=active]:bg-white/10 data-[state=active]:text-white text-muted-foreground">RAG</TabsTrigger>
            <TabsTrigger value="config" className="data-[state=active]:bg-white/10 data-[state=active]:text-white text-muted-foreground">Config</TabsTrigger>
          </TabsList>

          <TabsContent value="collection" className="space-y-4">
            <EndpointCard
              method="POST"
              path="/api/mcp/collect"
              description="Start a new data collection workflow"
            />
            <EndpointCard
              method="GET"
              path="/api/mcp/browse"
              description="Browse collected records"
            />
            <EndpointCard
              method="DELETE"
              path="/api/mcp/item/{id}"
              description="Delete a specific record"
            />
          </TabsContent>

          <TabsContent value="rag" className="space-y-4">
            <EndpointCard
              method="POST"
              path="/api/mcp/generate"
              description="Generate RAG response for a query"
            />
            <EndpointCard
              method="GET"
              path="/api/mcp/search"
              description="Search records using vector similarity"
            />
          </TabsContent>

          <TabsContent value="config" className="space-y-4">
            <EndpointCard
              method="POST"
              path="/api/config/test-llm"
              description="Test LLM connection"
            />
            <EndpointCard
              method="POST"
              path="/api/config/save"
              description="Save configuration"
            />
          </TabsContent>
        </Tabs>
      </motion.div>

      {/* Integration Guide */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.3 }}
        className="glass-panel rounded-xl p-6"
      >
        <h3 className="text-lg font-medium text-white mb-6 flex items-center gap-2">
          <Code2 className="w-5 h-5 text-emerald-400" />
          Integration Examples
        </h3>

        <div className="space-y-6">
          <div>
            <h4 className="text-sm font-medium text-white/80 mb-3">Start Collection</h4>
            <pre className="bg-black/40 border border-white/10 p-4 rounded-xl text-xs overflow-x-auto text-white/70 font-mono">
              {`curl -X POST http://localhost:8000/api/mcp/collect \\
  -H "Content-Type: application/json" \\
  -d '{
    "query": "laptops under 40000",
    "context": "products",
    "required_fields": ["name", "price", "specs"],
    "max_records": 50
  }'`}
            </pre>
          </div>

          <div>
            <h4 className="text-sm font-medium text-white/80 mb-3">RAG Query</h4>
            <pre className="bg-black/40 border border-white/10 p-4 rounded-xl text-xs overflow-x-auto text-white/70 font-mono">
              {`curl -X POST http://localhost:8000/api/mcp/generate \\
  -H "Content-Type: application/json" \\
  -d '{
    "query": "Find laptops under 40000",
    "max_results": 5
  }'`}
            </pre>
          </div>
        </div>
      </motion.div>
    </div>
  );
};

const EndpointCard = ({ method, path, description }) => {
  const methodColors = {
    GET: 'bg-blue-500/20 text-blue-300 border-blue-500/30',
    POST: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30',
    DELETE: 'bg-red-500/20 text-red-300 border-red-500/30',
  };

  return (
    <div className="flex items-start gap-4 p-4 bg-white/5 border border-white/10 rounded-xl hover:bg-white/[0.07] transition-colors group">
      <div className={`px-2 py-1 rounded text-xs font-bold border ${methodColors[method]}`}>
        {method}
      </div>
      <div className="flex-1">
        <code className="text-sm font-mono text-white group-hover:text-purple-300 transition-colors">{path}</code>
        <p className="text-sm text-muted-foreground mt-1">{description}</p>
      </div>
    </div>
  );
};

export default MCPPage;