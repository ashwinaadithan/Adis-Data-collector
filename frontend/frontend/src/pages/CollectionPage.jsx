import React, { useState, useEffect } from 'react';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '../components/ui/card';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Textarea } from '../components/ui/textarea';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../components/ui/select';
import { Checkbox } from '../components/ui/checkbox';
import { Slider } from '../components/ui/slider';
import { AgentTimeline } from '../components/AgentTimeline';
import { LogsViewer } from '../components/LogsViewer';
import { ProgressBar } from '../components/ProgressBar';
import { Play, Square } from 'lucide-react';
import { collectionAPI } from '../lib/api';
import useCollectionStore from '../stores/useCollectionStore';
import { useWebSocket } from '../hooks/useWebSocket';
import { toast } from 'sonner';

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
      {/* Collection Form */}
      <Card>
        <CardHeader>
          <CardTitle className="font-heading">Start Data Collection</CardTitle>
          <CardDescription>Configure and launch a new collection workflow</CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="space-y-2">
            <Label htmlFor="query">Search Query</Label>
            <Textarea
              id="query"
              placeholder="e.g., laptops under 40000"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              disabled={status === 'running'}
              className="min-h-[80px]"
            />
          </div>

          <div className="grid md:grid-cols-2 gap-6">
            <div className="space-y-2">
              <Label>Context</Label>
              <Select value={context} onValueChange={setContext} disabled={status === 'running'}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {CONTEXT_OPTIONS.map(opt => (
                    <SelectItem key={opt} value={opt}>{opt}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-2">
              <Label>Max Records: {maxRecords}</Label>
              <Slider
                value={[maxRecords]}
                onValueChange={([value]) => setMaxRecords(value)}
                min={10}
                max={200}
                step={10}
                disabled={status === 'running'}
                className="py-4"
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label>Required Fields</Label>
            <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
              {FIELD_OPTIONS.map(field => (
                <div key={field.id} className="flex items-center space-x-2">
                  <Checkbox
                    id={field.id}
                    checked={requiredFields.includes(field.id)}
                    onCheckedChange={() => handleFieldToggle(field.id)}
                    disabled={status === 'running'}
                  />
                  <label
                    htmlFor={field.id}
                    className="text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70"
                  >
                    {field.label}
                  </label>
                </div>
              ))}
            </div>
          </div>

          <div className="flex gap-3">
            {status !== 'running' ? (
              <Button onClick={handleStartCollection} disabled={isStarting} size="lg" className="w-full md:w-auto">
                <Play className="w-4 h-4 mr-2" />
                {isStarting ? 'Starting...' : 'Start Collection'}
              </Button>
            ) : (
              <Button onClick={handleStopCollection} variant="destructive" size="lg" className="w-full md:w-auto">
                <Square className="w-4 h-4 mr-2" />
                Stop Collection
              </Button>
            )}
            
            {status !== 'running' && (
              <Button onClick={handleReset} variant="outline" size="lg">
                Reset
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Progress Bar */}
      {status === 'running' && (
        <ProgressBar current={recordsCollected} max={maxRecords} elapsedTime={elapsedTime} />
      )}

      {/* Agent Timeline and Logs */}
      {taskId && (
        <div className="grid lg:grid-cols-2 gap-6">
          <AgentTimeline agents={agents} />
          <LogsViewer logs={logs} onClear={clearLogs} />
        </div>
      )}
    </div>
  );
};

export default CollectionPage;