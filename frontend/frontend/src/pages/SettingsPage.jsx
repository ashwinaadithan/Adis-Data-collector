import React, { useState, useEffect } from 'react';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '../components/ui/card';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Slider } from '../components/ui/slider';
import { Switch } from '../components/ui/switch';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/ui/tabs';
import { Badge } from '../components/ui/badge';
import { CheckCircle2, XCircle, Loader2, Save } from 'lucide-react';
import { configAPI } from '../lib/api';
import useConfigStore from '../stores/useConfigStore';
import { toast } from 'sonner';

const TestConnection = ({ type, config, onTest }) => {
  const [status, setStatus] = useState('idle'); // idle, testing, success, error
  const [message, setMessage] = useState('');

  const handleTest = async () => {
    setStatus('testing');
    setMessage('');
    
    try {
      const response = await onTest(config);
      setStatus('success');
      setMessage(response.message || 'Connection successful');
      toast.success(`${type} connection successful`);
    } catch (error) {
      setStatus('error');
      setMessage(error.message);
      toast.error(`${type} connection failed`);
    }
  };

  return (
    <div className="flex items-center gap-3">
      <Button onClick={handleTest} disabled={status === 'testing'} variant="outline">
        {status === 'testing' ? (
          <Loader2 className="w-4 h-4 animate-spin mr-2" />
        ) : status === 'success' ? (
          <CheckCircle2 className="w-4 h-4 text-success mr-2" />
        ) : status === 'error' ? (
          <XCircle className="w-4 h-4 text-destructive mr-2" />
        ) : null}
        Test Connection
      </Button>
      {message && (
        <span className={`text-sm ${status === 'success' ? 'text-success' : 'text-destructive'}`}>
          {message}
        </span>
      )}
    </div>
  );
};

export const SettingsPage = () => {
  const { llmConfig, setLLMConfig, embeddingConfig, setEmbeddingConfig, dbConfig, setDBConfig } = useConfigStore();
  const [isSaving, setIsSaving] = useState(false);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    loadConfig();
  }, []);

  const loadConfig = async () => {
    setIsLoading(true);
    try {
      const config = await configAPI.getConfig();
      if (config.llm) {
        setLLMConfig(config.llm);
      }
      if (config.embedding) {
        setEmbeddingConfig(config.embedding);
      }
      if (config.database) {
        setDBConfig(config.database);
      }
    } catch (error) {
      toast.error('Failed to load configuration: ' + error.message);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSaveConfig = async () => {
    setIsSaving(true);
    try {
      await configAPI.saveConfig({
        llm: llmConfig,
        embedding: embeddingConfig,
        database: dbConfig,
      });
      toast.success('Configuration saved successfully');
    } catch (error) {
      toast.error('Failed to save configuration: ' + error.message);
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Save Button */}
      <div className="flex justify-between items-center">
        <h1 className="text-3xl font-heading font-bold">Settings</h1>
        <Button onClick={handleSaveConfig} disabled={isSaving}>
          <Save className="w-4 h-4 mr-2" />
          {isSaving ? 'Saving...' : 'Save Configuration'}
        </Button>
      </div>

      <Tabs defaultValue="llm" className="space-y-6">
        <TabsList className="grid w-full md:w-fit grid-cols-3">
          <TabsTrigger value="llm">LLM</TabsTrigger>
          <TabsTrigger value="embedding">Embedding</TabsTrigger>
          <TabsTrigger value="database">Database</TabsTrigger>
        </TabsList>

        {/* LLM Configuration */}
        <TabsContent value="llm">
          <Card>
            <CardHeader>
              <CardTitle className="font-heading">LLM Configuration</CardTitle>
              <CardDescription>Configure your language model endpoint</CardDescription>
            </CardHeader>
            <CardContent className="space-y-6">
              <div className="space-y-2">
                <Label>Provider</Label>
                <Badge variant="secondary">{llmConfig.provider}</Badge>
              </div>

              <div className="space-y-2">
                <Label htmlFor="llm-endpoint">Endpoint URL</Label>
                <Input
                  id="llm-endpoint"
                  placeholder="http://3.25.79.227:8080/completion"
                  value={llmConfig.endpoint}
                  onChange={(e) => setLLMConfig({ endpoint: e.target.value })}
                />
              </div>

              <div className="space-y-2">
                <Label>Temperature: {llmConfig.temperature}</Label>
                <Slider
                  value={[llmConfig.temperature]}
                  onValueChange={([value]) => setLLMConfig({ temperature: value })}
                  min={0}
                  max={1}
                  step={0.1}
                  className="py-4"
                />
              </div>

              <div className="space-y-2">
                <Label htmlFor="max-tokens">Max Tokens</Label>
                <Input
                  id="max-tokens"
                  type="number"
                  value={llmConfig.maxTokens}
                  onChange={(e) => setLLMConfig({ maxTokens: parseInt(e.target.value) })}
                />
              </div>

              <TestConnection
                type="LLM"
                config={llmConfig}
                onTest={configAPI.testLLM}
              />
            </CardContent>
          </Card>
        </TabsContent>

        {/* Embedding Configuration */}
        <TabsContent value="embedding">
          <Card>
            <CardHeader>
              <CardTitle className="font-heading">Embedding Configuration</CardTitle>
              <CardDescription>Configure embedding model and search parameters</CardDescription>
            </CardHeader>
            <CardContent className="space-y-6">
              <div className="space-y-2">
                <Label>Provider</Label>
                <Badge variant="secondary">{embeddingConfig.provider}</Badge>
              </div>

              <div className="space-y-2">
                <Label htmlFor="model">Model Name</Label>
                <Input
                  id="model"
                  value={embeddingConfig.model}
                  onChange={(e) => setEmbeddingConfig({ model: e.target.value })}
                />
              </div>

              <div className="flex items-center justify-between">
                <div className="space-y-0.5">
                  <Label>Hybrid Search</Label>
                  <p className="text-xs text-muted-foreground">Combine dense and sparse vectors</p>
                </div>
                <Switch
                  checked={embeddingConfig.hybridSearch}
                  onCheckedChange={(checked) => setEmbeddingConfig({ hybridSearch: checked })}
                />
              </div>

              {embeddingConfig.hybridSearch && (
                <>
                  <div className="space-y-2">
                    <Label>Dense Weight: {embeddingConfig.denseWeight}</Label>
                    <Slider
                      value={[embeddingConfig.denseWeight]}
                      onValueChange={([value]) => setEmbeddingConfig({ denseWeight: value })}
                      min={0}
                      max={1}
                      step={0.1}
                      className="py-4"
                    />
                  </div>

                  <div className="space-y-2">
                    <Label>Sparse Weight: {embeddingConfig.sparseWeight}</Label>
                    <Slider
                      value={[embeddingConfig.sparseWeight]}
                      onValueChange={([value]) => setEmbeddingConfig({ sparseWeight: value })}
                      min={0}
                      max={1}
                      step={0.1}
                      className="py-4"
                    />
                  </div>
                </>
              )}

              <TestConnection
                type="Embedding"
                config={embeddingConfig}
                onTest={configAPI.testEmbedding}
              />
            </CardContent>
          </Card>
        </TabsContent>

        {/* Database Configuration */}
        <TabsContent value="database">
          <Card>
            <CardHeader>
              <CardTitle className="font-heading">Database Configuration</CardTitle>
              <CardDescription>Configure NeonDB and Milvus connections</CardDescription>
            </CardHeader>
            <CardContent className="space-y-6">
              <div className="space-y-2">
                <Label htmlFor="neon-url">NeonDB URL</Label>
                <Input
                  id="neon-url"
                  type="password"
                  placeholder="postgresql://..."
                  value={dbConfig.neonUrl}
                  onChange={(e) => setDBConfig({ neonUrl: e.target.value })}
                />
              </div>

              <TestConnection
                type="NeonDB"
                config={{ url: dbConfig.neonUrl }}
                onTest={configAPI.testNeonDB}
              />

              <div className="space-y-2">
                <Label htmlFor="milvus-url">Milvus URL</Label>
                <Input
                  id="milvus-url"
                  placeholder="http://localhost:19530"
                  value={dbConfig.milvusUrl}
                  onChange={(e) => setDBConfig({ milvusUrl: e.target.value })}
                />
              </div>

              <TestConnection
                type="Milvus"
                config={{ url: dbConfig.milvusUrl }}
                onTest={configAPI.testMilvus}
              />
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
};

export default SettingsPage;