import React, { useRef, useEffect } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Badge } from './ui/badge';
import { ScrollArea } from './ui/scroll-area';
import { Button } from './ui/button';
import { Trash2 } from 'lucide-react';
import { cn } from '../lib/utils';
import { formatDate } from '../lib/utils';

const LogEntry = ({ log }) => {
  const levelColors = {
    info: 'bg-primary/10 text-primary',
    warning: 'bg-warning/10 text-warning',
    error: 'bg-destructive/10 text-destructive',
    success: 'bg-success/10 text-success',
  };

  return (
    <div className="flex gap-3 py-2 px-3 hover:bg-muted/50 rounded-md smooth-transition animate-slide-in">
      <Badge className={cn('text-xs h-fit', levelColors[log.level])} variant="secondary">
        {log.level}
      </Badge>
      <div className="flex-1 space-y-1">
        <div className="flex items-center gap-2">
          <span className="text-xs font-mono text-primary font-semibold">{log.agent}</span>
          <span className="text-xs text-muted-foreground">{formatDate(log.timestamp)}</span>
        </div>
        <p className="text-sm text-foreground">{log.message}</p>
      </div>
    </div>
  );
};

export const LogsViewer = ({ logs, onClear }) => {
  const scrollRef = useRef(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [logs]);

  return (
    <Card className="h-full flex flex-col">
      <CardHeader className="flex flex-row items-center justify-between pb-3">
        <CardTitle className="font-heading">Realtime Logs</CardTitle>
        <Button variant="ghost" size="sm" onClick={onClear}>
          <Trash2 className="w-4 h-4" />
        </Button>
      </CardHeader>
      <CardContent className="flex-1 overflow-hidden">
        <ScrollArea className="h-full custom-scrollbar" ref={scrollRef}>
          <div className="space-y-1">
            {logs.length === 0 ? (
              <p className="text-sm text-muted-foreground text-center py-8">No logs yet</p>
            ) : (
              logs.map((log, index) => <LogEntry key={index} log={log} />)
            )}
          </div>
        </ScrollArea>
      </CardContent>
    </Card>
  );
};