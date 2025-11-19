import React from 'react';
import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Badge } from './ui/badge';
import { motion } from 'framer-motion';
import { Bot, Search, Shield, Database, Cloud, CheckCircle2, Loader2, XCircle, Circle } from 'lucide-react';
import { cn } from '../lib/utils';

const agentIcons = {
  supervisor: Bot,
  search: Search,
  verifier: Shield,
  collector: Database,
  storage: Cloud,
  mcp: CheckCircle2,
};

const getStatusIcon = (status) => {
  switch (status) {
    case 'working':
      return Loader2;
    case 'complete':
      return CheckCircle2;
    case 'failed':
      return XCircle;
    default:
      return Circle;
  }
};

const AgentCard = ({ name, agent, index }) => {
  const Icon = agentIcons[name] || Bot;
  const StatusIcon = getStatusIcon(agent.status);
  
  return (
    <motion.div
      initial={{ opacity: 0, x: -20 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ duration: 0.3, delay: index * 0.1 }}
      className="relative"
    >
      <Card className={cn(
        "border-l-4 smooth-transition",
        agent.status === 'idle' && "border-l-muted",
        agent.status === 'working' && "border-l-primary glow-primary",
        agent.status === 'complete' && "border-l-success",
        agent.status === 'failed' && "border-l-destructive"
      )}>
        <CardContent className="p-4">
          <div className="flex items-start gap-3">
            <div className={cn(
              "w-10 h-10 rounded-lg flex items-center justify-center",
              agent.status === 'idle' && "bg-muted",
              agent.status === 'working' && "bg-primary/20",
              agent.status === 'complete' && "bg-success/20",
              agent.status === 'failed' && "bg-destructive/20"
            )}>
              <Icon className={cn(
                "w-5 h-5",
                agent.status === 'idle' && "text-muted-foreground",
                agent.status === 'working' && "text-primary",
                agent.status === 'complete' && "text-success",
                agent.status === 'failed' && "text-destructive"
              )} />
            </div>
            
            <div className="flex-1 space-y-1">
              <div className="flex items-center justify-between">
                <h4 className="font-heading font-semibold text-sm capitalize">{name}</h4>
                <StatusIcon className={cn(
                  "w-4 h-4",
                  agent.status === 'working' && "animate-spin text-primary",
                  agent.status === 'complete' && "text-success",
                  agent.status === 'failed' && "text-destructive",
                  agent.status === 'idle' && "text-muted-foreground"
                )} />
              </div>
              
              {agent.message && (
                <p className="text-xs text-muted-foreground">{agent.message}</p>
              )}
              
              <div className="flex items-center gap-2 mt-2">
                <Badge variant={agent.status === 'working' ? 'default' : 'secondary'} className="text-xs">
                  {agent.status}
                </Badge>
                
                {name === 'search' && agent.sourcesFound > 0 && (
                  <span className="text-xs text-muted-foreground">
                    {agent.sourcesFound} sources
                  </span>
                )}
                
                {name === 'collector' && agent.recordsCollected > 0 && (
                  <span className="text-xs text-muted-foreground">
                    {agent.recordsCollected} records
                  </span>
                )}
                
                {name === 'storage' && agent.avgConfidence > 0 && (
                  <span className="text-xs text-muted-foreground">
                    {(agent.avgConfidence * 100).toFixed(1)}% confidence
                  </span>
                )}
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    </motion.div>
  );
};

export const AgentTimeline = ({ agents }) => {
  return (
    <Card className="h-full">
      <CardHeader>
        <CardTitle className="font-heading">Agent Workflow</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {Object.entries(agents).map(([name, agent], index) => (
          <AgentCard key={name} name={name} agent={agent} index={index} />
        ))}
      </CardContent>
    </Card>
  );
};