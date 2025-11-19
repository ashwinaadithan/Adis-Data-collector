import { useEffect, useRef } from 'react';
import WebSocketClient from '../lib/websocket';
import useCollectionStore from '../stores/useCollectionStore';

export const useWebSocket = (taskId) => {
  const wsRef = useRef(null);
  const { updateAgent, addLog, addCommunication, setRecordsCollected, setStatus } = useCollectionStore();

  useEffect(() => {
    if (!taskId) return;

    wsRef.current = new WebSocketClient();
    wsRef.current.connect(taskId);

    // Handle agent status updates
    wsRef.current.on('agent_status', (data) => {
      updateAgent(data.agent, {
        status: data.status,
        message: data.message || '',
        progress: data.progress || 0,
      });
    });

    // Handle log messages
    wsRef.current.on('log', (data) => {
      addLog({
        level: data.level,
        agent: data.agent,
        message: data.message,
      });
    });

    // Handle progress updates
    wsRef.current.on('progress', (data) => {
      if (data.records_collected !== undefined) {
        setRecordsCollected(data.records_collected);
      }
      if (data.status) {
        setStatus(data.status);
      }
    });

    // Handle completion
    wsRef.current.on('complete', (data) => {
      setStatus('complete');
      addLog({
        level: 'info',
        agent: 'system',
        message: `Collection completed with ${data.total_records} records`,
      });
    });

    // Handle agent communications
    wsRef.current.on('agent_communication', (data) => {
      addCommunication({
        from: data.from,
        to: data.to,
        message: data.message,
        action: data.action,
        data: data.data,
      });
    });

    // Handle errors
    wsRef.current.on('error', (data) => {
      setStatus('error');
      addLog({
        level: 'error',
        agent: 'system',
        message: data.error || 'An error occurred',
      });
    });

    return () => {
      if (wsRef.current) {
        wsRef.current.disconnect();
      }
    };
  }, [taskId, updateAgent, addLog, addCommunication, setRecordsCollected, setStatus]);

  return wsRef.current;
};