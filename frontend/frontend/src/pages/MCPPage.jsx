import React, { useState, useEffect } from 'react';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '../components/ui/card';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/ui/tabs';
import { CheckCircle2, XCircle, Activity, Server, Code2, Link2 } from 'lucide-react';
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
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h1 className="text-3xl font-heading font-bold">MCP Server</h1>
        <Button onClick={fetchServerInfo} disabled={isLoading}>
          {isLoading ? 'Refreshing...' : 'Refresh'}
        </Button>
      </div>

      {/* Server Status */}
      <Card>
        <CardHeader>
          <CardTitle className="font-heading flex items-center gap-2">
            <Server className="w-5 h-5" />
            Server Status
          </CardTitle>
        </CardHeader>
        <CardContent>
          {status ? (
            <div className="grid md:grid-cols-3 gap-6">
              <div className="space-y-2">
                <p className="text-sm text-muted-foreground">Status</p>
                <div className="flex items-center gap-2">
                  {status.running ? (
                    <CheckCircle2 className="w-5 h-5 text-success" />
                  ) : (
                    <XCircle className="w-5 h-5 text-destructive" />
                  )}
                  <Badge variant={status.running ? 'default' : 'destructive'}>
                    {status.running ? 'Running' : 'Stopped'}
                  </Badge>
                </div>
              </div>

              <div className="space-y-2">
                <p className="text-sm text-muted-foreground">Endpoint</p>
                <code className="text-sm bg-muted px-3 py-1 rounded">
                  {status.endpoint || 'localhost:8000'}
                </code>
              </div>

              <div className="space-y-2">
                <p className="text-sm text-muted-foreground">Uptime</p>
                <p className="text-lg font-semibold">{status.uptime || 'N/A'}</p>
              </div>
            </div>
          ) : (
            <div className="flex items-center justify-center h-32">
              <Activity className="w-8 h-8 animate-pulse text-primary" />
            </div>
          )}
        </CardContent>
      </Card>

      {/* Endpoints */}
      <Card>
        <CardHeader>
          <CardTitle className="font-heading flex items-center gap-2">
            <Link2 className="w-5 h-5" />
            Available Endpoints
          </CardTitle>
          <CardDescription>API endpoints for external LLM integration</CardDescription>
        </CardHeader>
        <CardContent>
          <Tabs defaultValue="collection">
            <TabsList className="grid w-full grid-cols-3">
              <TabsTrigger value="collection">Collection</TabsTrigger>
              <TabsTrigger value="rag">RAG</TabsTrigger>
              <TabsTrigger value="config">Config</TabsTrigger>
            </TabsList>

            <TabsContent value="collection" className="space-y-4 mt-4">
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

            <TabsContent value="rag" className="space-y-4 mt-4">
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

            <TabsContent value="config" className="space-y-4 mt-4">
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
        </CardContent>
      </Card>

      {/* Integration Guide */}
      <Card>
        <CardHeader>
          <CardTitle className="font-heading flex items-center gap-2">
            <Code2 className="w-5 h-5" />
            Integration Guide
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div>
            <h4 className="font-semibold mb-2">Example: Start Collection</h4>
            <pre className="bg-muted p-4 rounded text-xs overflow-x-auto">
{`curl -X POST http://localhost:8000/api/mcp/collect \
  -H "Content-Type: application/json" \
  -d '{
    "query": "laptops under 40000",
    "context": "products",
    "required_fields": ["name", "price", "specs"],
    "max_records": 50
  }'`}
            </pre>
          </div>

          <div>
            <h4 className="font-semibold mb-2">Example: RAG Query</h4>
            <pre className="bg-muted p-4 rounded text-xs overflow-x-auto">
{`curl -X POST http://localhost:8000/api/mcp/generate \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Find laptops under 40000",
    "max_results": 5
  }'`}
            </pre>
          </div>
        </CardContent>
      </Card>
    </div>
  );
};

const EndpointCard = ({ method, path, description }) => {
  const methodColors = {
    GET: 'bg-primary/10 text-primary',
    POST: 'bg-success/10 text-success',
    DELETE: 'bg-destructive/10 text-destructive',
  };

  return (
    <div className="flex items-start gap-4 p-4 border border-border rounded-lg">
      <Badge className={methodColors[method]}>{method}</Badge>
      <div className="flex-1">
        <code className="text-sm font-mono">{path}</code>
        <p className="text-sm text-muted-foreground mt-1">{description}</p>
      </div>
    </div>
  );
};

export default MCPPage;