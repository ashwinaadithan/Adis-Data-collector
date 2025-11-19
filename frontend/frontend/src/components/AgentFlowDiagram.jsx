import React from 'react';
import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Badge } from './ui/badge';
import { motion } from 'framer-motion';
import { Bot, Search, Shield, Database, Cloud, ArrowRight, CheckCircle2, Loader2 } from 'lucide-react';
import { cn } from '../lib/utils';

const agentConfig = {
  supervisor: { icon: Bot, label: 'Supervisor', color: 'primary', description: 'Orchestrates workflow' },
  search: { icon: Search, label: 'Search', color: 'success', description: 'Finds sources' },
  verifier: { icon: Shield, label: 'Verifier', color: 'warning', description: 'Validates quality' },
  collector: { icon: Database, label: 'Collector', color: 'info', description: 'Extracts data' },
  storage: { icon: Cloud, label: 'Storage', color: 'secondary', description: 'Saves & embeds' },
  mcp: { icon: CheckCircle2, label: 'MCP', color: 'primary', description: 'RAG ready' },
};

const AgentNode = ({ agent, status, message, communications, index }) => {
  const config = agentConfig[agent] || { icon: Bot, label: agent, color: 'primary' };
  const Icon = config.icon;
  const StatusIcon = status === 'working' ? Loader2 : status === 'complete' ? CheckCircle2 : null;

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, delay: index * 0.1 }}
      className="relative"
    >
      <Card className={cn(
        "border-2 transition-all",
        status === 'idle' && "border-muted bg-muted/20",
        status === 'working' && "border-primary bg-primary/10 shadow-lg shadow-primary/20",
        status === 'complete' && "border-success bg-success/10 shadow-lg shadow-success/20"
      )}>
        <CardContent className="p-4">
          <div className="flex items-start gap-3">
            <div className={cn(
              "w-12 h-12 rounded-lg flex items-center justify-center flex-shrink-0",
              status === 'idle' && "bg-muted",
              status === 'working' && "bg-primary/20 animate-pulse",
              status === 'complete' && "bg-success/20"
            )}>
              <Icon className={cn(
                "w-6 h-6",
                status === 'idle' && "text-muted-foreground",
                status === 'working' && "text-primary",
                status === 'complete' && "text-success"
              )} />
            </div>
            
            <div className="flex-1 min-w-0">
              <div className="flex items-center justify-between mb-1">
                <h4 className="font-heading font-semibold text-sm">{config.label}</h4>
                {StatusIcon && (
                  <StatusIcon className={cn(
                    "w-4 h-4",
                    status === 'working' && "animate-spin text-primary",
                    status === 'complete' && "text-success"
                  )} />
                )}
              </div>
              
              <p className="text-xs text-muted-foreground mb-2">{config.description}</p>
              
              {message && (
                <p className="text-xs font-medium mb-2">{message}</p>
              )}
              
              {communications && communications.length > 0 && (
                <div className="space-y-1 mt-2 pt-2 border-t border-border/50">
                  {communications.slice(-2).map((comm, idx) => (
                    <div key={idx} className="text-xs text-muted-foreground">
                      <span className="font-semibold">→ {comm.to}:</span> {comm.message}
                    </div>
                  ))}
                </div>
              )}
              
              <Badge 
                variant={status === 'working' ? 'default' : status === 'complete' ? 'default' : 'secondary'}
                className="mt-2 text-xs"
              >
                {status}
              </Badge>
            </div>
          </div>
        </CardContent>
      </Card>
      
      {/* Arrow to next agent */}
      {index < 5 && (
        <div className="flex justify-center my-2">
          <ArrowRight className="w-5 h-5 text-muted-foreground" />
        </div>
      )}
    </motion.div>
  );
};

const CommunicationFlow = ({ communications }) => {
  if (!communications || communications.length === 0) return null;

  return (
    <div className="space-y-2 mt-4">
      <h5 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">
        Agent Communications
      </h5>
      <div className="space-y-2 max-h-48 overflow-y-auto">
        {communications.map((comm, idx) => (
          <motion.div
            key={idx}
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            className="text-xs p-2 rounded bg-muted/50 border-l-2 border-primary"
          >
            <div className="flex items-center gap-2 mb-1">
              <Badge variant="outline" className="text-xs">
                {comm.from}
              </Badge>
              <ArrowRight className="w-3 h-3 text-muted-foreground" />
              <Badge variant="outline" className="text-xs">
                {comm.to}
              </Badge>
              <Badge variant="secondary" className="text-xs ml-auto">
                {comm.action}
              </Badge>
            </div>
            <p className="text-muted-foreground">{comm.message}</p>
            {comm.data && (
              <div className="mt-1 text-xs text-muted-foreground/80">
                {Object.entries(comm.data).slice(0, 3).map(([key, value]) => (
                  <span key={key} className="mr-2">
                    <span className="font-semibold">{key}:</span> {String(value)}
                  </span>
                ))}
              </div>
            )}
          </motion.div>
        ))}
      </div>
    </div>
  );
};

export const AgentFlowDiagram = ({ agents, communications = [] }) => {
  const agentOrder = ['supervisor', 'search', 'verifier', 'collector', 'storage', 'mcp'];
  
  // Group communications by agent
  const communicationsByAgent = {};
  communications.forEach(comm => {
    if (!communicationsByAgent[comm.from]) {
      communicationsByAgent[comm.from] = [];
    }
    communicationsByAgent[comm.from].push(comm);
  });

  return (
    <Card className="h-full">
      <CardHeader>
        <CardTitle className="font-heading flex items-center gap-2">
          <Bot className="w-5 h-5" />
          Multi-Agent Communication Flow
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Agent Flow */}
        <div className="space-y-2">
          {agentOrder.map((agentName, index) => (
            <React.Fragment key={agentName}>
              <AgentNode
                agent={agentName}
                status={agents[agentName]?.status || 'idle'}
                message={agents[agentName]?.message || ''}
                communications={communicationsByAgent[agentName] || []}
                index={index}
              />
            </React.Fragment>
          ))}
        </div>
        
        {/* Communication Log */}
        <CommunicationFlow communications={communications} />
      </CardContent>
    </Card>
  );
};

export default AgentFlowDiagram;

