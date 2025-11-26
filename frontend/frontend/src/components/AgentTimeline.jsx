import React from 'react';
import { motion } from 'framer-motion';
import { Bot, Search, Shield, Database, Cloud, CheckCircle2, Loader2, XCircle, Circle, Activity } from 'lucide-react';
import { cn } from '../lib/utils';

const agentIcons = {
  supervisor: Bot,
  search: Search,
  verifier: Shield,
  collector: Database,
  storage: Cloud,
  mcp: CheckCircle2,
};

const AgentCard = ({ name, agent, index }) => {
  const Icon = agentIcons[name] || Bot;

  return (
    <motion.div
      initial={{ opacity: 0, x: -20 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ duration: 0.3, delay: index * 0.1 }}
      className="relative pl-8 pb-8 last:pb-0"
    >
      {/* Connecting Line */}
      <div className="absolute left-[11px] top-8 bottom-0 w-px bg-border last:hidden" />

      {/* Status Dot */}
      <div className={cn(
        "absolute left-0 top-1 w-6 h-6 rounded-full border-2 flex items-center justify-center bg-background z-10 transition-colors duration-300",
        agent.status === 'idle' && "border-muted text-muted-foreground",
        agent.status === 'working' && "border-primary text-primary",
        agent.status === 'complete' && "border-emerald-500 text-emerald-500",
        agent.status === 'failed' && "border-destructive text-destructive"
      )}>
        <div className={cn(
          "w-2 h-2 rounded-full",
          agent.status === 'working' && "bg-primary animate-pulse",
          agent.status === 'complete' && "bg-emerald-500",
          agent.status === 'failed' && "bg-destructive",
          agent.status === 'idle' && "bg-muted-foreground/30"
        )} />
      </div>

      <div className={cn(
        "rounded-lg p-4 border transition-all duration-200",
        agent.status === 'idle' && "bg-card border-border",
        agent.status === 'working' && "bg-secondary/50 border-primary/20",
        agent.status === 'complete' && "bg-emerald-500/5 border-emerald-500/20",
        agent.status === 'failed' && "bg-destructive/5 border-destructive/20"
      )}>
        <div className="flex items-start gap-3">
          <div className={cn(
            "p-2 rounded-md",
            agent.status === 'idle' && "bg-secondary text-muted-foreground",
            agent.status === 'working' && "bg-primary/10 text-primary",
            agent.status === 'complete' && "bg-emerald-500/10 text-emerald-600",
            agent.status === 'failed' && "bg-destructive/10 text-destructive"
          )}>
            <Icon className="w-4 h-4" />
          </div>

          <div className="flex-1 min-w-0">
            <div className="flex items-center justify-between mb-1">
              <h4 className="font-medium text-sm capitalize">{name} Agent</h4>
              {agent.status === 'working' && (
                <Activity className="w-3 h-3 text-primary animate-pulse" />
              )}
            </div>

            {agent.message && (
              <p className="text-xs text-muted-foreground leading-relaxed mb-2">{agent.message}</p>
            )}

            <div className="flex flex-wrap gap-2">
              <span className={cn(
                "text-[10px] px-2 py-0.5 rounded-full uppercase font-medium border",
                agent.status === 'working' ? "bg-primary/10 border-primary/20 text-primary" :
                  agent.status === 'complete' ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-600" :
                    "bg-secondary border-border text-muted-foreground"
              )}>
                {agent.status}
              </span>

              {name === 'search' && agent.sourcesFound > 0 && (
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-secondary border border-border text-muted-foreground">
                  {agent.sourcesFound} Sources
                </span>
              )}

              {name === 'collector' && agent.recordsCollected > 0 && (
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-secondary border border-border text-muted-foreground">
                  {agent.recordsCollected} Records
                </span>
              )}

              {name === 'storage' && agent.avgConfidence > 0 && (
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-secondary border border-border text-muted-foreground">
                  {(agent.avgConfidence * 100).toFixed(0)}% Conf
                </span>
              )}
            </div>
          </div>
        </div>
      </div>
    </motion.div>
  );
};

export const AgentTimeline = ({ agents }) => {
  return (
    <div className="space-y-0">
      {Object.entries(agents).map(([name, agent], index) => (
        <AgentCard key={name} name={name} agent={agent} index={index} />
      ))}
    </div>
  );
};