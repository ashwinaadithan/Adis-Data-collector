import React, { useRef, useEffect } from 'react';
import { ScrollArea } from './ui/scroll-area';
import { Trash2, Terminal, ChevronRight } from 'lucide-react';
import { cn } from '../lib/utils';
import { formatDate } from '../lib/utils';

const LogEntry = ({ log }) => {
  const levelColors = {
    info: 'text-blue-400',
    warning: 'text-yellow-400',
    error: 'text-red-400',
    success: 'text-emerald-400',
  };

  return (
    <div className="flex gap-2 py-1 px-2 hover:bg-white/5 rounded transition-colors font-mono text-xs leading-relaxed">
      <span className="text-muted-foreground shrink-0">[{new Date(log.timestamp).toLocaleTimeString()}]</span>
      <span className={cn("font-bold shrink-0 w-20 uppercase", levelColors[log.level])}>
        {log.level}
      </span>
      <span className="text-purple-400 shrink-0 font-semibold">
        {log.agent} <ChevronRight className="w-3 h-3 inline -mt-0.5" />
      </span>
      <span className="text-white/80 break-all">{log.message}</span>
    </div>
  );
};

export const LogsViewer = ({ logs, onClear }) => {
  const scrollRef = useRef(null);

  useEffect(() => {
    if (scrollRef.current) {
      const scrollContainer = scrollRef.current.querySelector('[data-radix-scroll-area-viewport]');
      if (scrollContainer) {
        scrollContainer.scrollTop = scrollContainer.scrollHeight;
      }
    }
  }, [logs]);

  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-medium text-white flex items-center gap-2">
          <Terminal className="w-5 h-5 text-muted-foreground" />
          System Logs
        </h3>
        <button
          onClick={onClear}
          className="p-2 rounded-lg hover:bg-white/10 text-muted-foreground hover:text-white transition-colors"
          title="Clear Logs"
        >
          <Trash2 className="w-4 h-4" />
        </button>
      </div>

      <div className="flex-1 bg-black/40 rounded-xl border border-white/10 overflow-hidden flex flex-col backdrop-blur-sm">
        <div className="flex items-center gap-2 px-4 py-2 border-b border-white/5 bg-white/5">
          <div className="flex gap-1.5">
            <div className="w-2.5 h-2.5 rounded-full bg-red-500/20 border border-red-500/50" />
            <div className="w-2.5 h-2.5 rounded-full bg-yellow-500/20 border border-yellow-500/50" />
            <div className="w-2.5 h-2.5 rounded-full bg-emerald-500/20 border border-emerald-500/50" />
          </div>
          <span className="text-[10px] font-mono text-muted-foreground ml-2">bash --verbose</span>
        </div>

        <ScrollArea className="flex-1 p-4 custom-scrollbar" ref={scrollRef}>
          <div className="space-y-0.5">
            {logs.length === 0 ? (
              <div className="text-muted-foreground/50 font-mono text-xs text-center mt-10">
                _ waiting for system events...
              </div>
            ) : (
              logs.map((log, index) => <LogEntry key={index} log={log} />)
            )}
          </div>
        </ScrollArea>
      </div>
    </div>
  );
};