import React, { useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Badge } from './ui/badge';
import { Button } from './ui/button';
import { ChevronDown, ChevronUp, Brain, Network, GitBranch, Zap, Shield, Database } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

export const MultiAgentOverview = () => {
  const [isExpanded, setIsExpanded] = useState(false);

  const features = [
    {
      icon: Brain,
      title: 'Supervisor Orchestration',
      description: 'Intelligent workflow coordinator using LangGraph that dynamically routes tasks between specialized agents based on state and context.',
      details: [
        'Analyzes query intent and plans execution strategy',
        'Manages retry logic and error handling (max 3 retries)',
        'Conditional routing based on data availability',
        'State management across agent transitions'
      ]
    },
    {
      icon: Network,
      title: 'Inter-Agent Communication',
      description: 'Agents communicate through shared state (AgentState) and pass structured data between workflow stages.',
      details: [
        'State-based communication via LangGraph',
        'Type-safe data passing (Pydantic models)',
        'Real-time progress broadcasting via WebSocket',
        'Event-driven architecture for scalability'
      ]
    },
    {
      icon: GitBranch,
      title: 'Conditional Workflow Routing',
      description: 'Dynamic decision-making at each step determines the next agent based on current state and requirements.',
      details: [
        'Supervisor evaluates state after each agent',
        'Routes to next agent or retries on failure',
        'Handles edge cases (no sources, low quality, etc.)',
        'Graceful degradation and error recovery'
      ]
    },
    {
      icon: Zap,
      title: 'Parallel Processing',
      description: 'Background workers handle I/O-intensive tasks (embedding generation, database writes) without blocking the main workflow.',
      details: [
        'AsyncIO for concurrent operations',
        'Background embedder worker for vector generation',
        'Database writer worker for batch inserts',
        'Non-blocking agent execution'
      ]
    },
    {
      icon: Shield,
      title: 'Quality Assurance',
      description: 'Multi-stage validation ensures only high-quality data enters the system.',
      details: [
        'Verifier Agent validates source quality',
        'Confidence scoring for extracted records',
        'Adaptive filtering based on field coverage',
        'Deduplication and data normalization'
      ]
    },
    {
      icon: Database,
      title: 'Two-Phase Commit',
      description: 'Ensures data consistency between PostgreSQL (NeonDB) and Milvus vector database.',
      details: [
        'Records saved to NeonDB first',
        'Embeddings generated asynchronously',
        'Vectors inserted to Milvus with metadata',
        'Atomic updates with rollback on failure'
      ]
    }
  ];

  const agentFlow = [
    {
      agent: 'Supervisor',
      role: 'Orchestrator',
      actions: ['Analyzes intent', 'Plans workflow', 'Routes to agents', 'Manages retries'],
      output: 'Workflow plan & routing decisions'
    },
    {
      agent: 'Search',
      role: 'Source Discovery',
      actions: ['Semantic query analysis', 'Tavily API integration', 'Source ranking', 'URL collection'],
      output: 'Candidate sources (10-15 URLs)'
    },
    {
      agent: 'Verifier',
      role: 'Quality Control',
      actions: ['URL validation', 'Data availability check', 'Source type detection', 'Relevance scoring'],
      output: 'Verified sources (6-8 high-quality)'
    },
    {
      agent: 'Collector',
      role: 'Data Extraction',
      actions: ['Multi-method extraction', 'JSON-LD parsing', 'Schema.org extraction', 'HTML scraping', 'LLM fallback'],
      output: 'Structured records (30-50 items)'
    },
    {
      agent: 'Storage',
      role: 'Persistence & Embedding',
      actions: ['Quality filtering', 'Deduplication', 'NeonDB insertion', 'Embedding generation', 'Milvus storage'],
      output: 'Embedded vectors ready for RAG'
    }
  ];

  return (
    <Card className="border-2 border-primary/20 bg-gradient-to-br from-primary/5 to-transparent">
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle className="font-heading flex items-center gap-2">
            <Brain className="w-5 h-5 text-primary" />
            Advanced Multi-Agent Architecture
          </CardTitle>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setIsExpanded(!isExpanded)}
            className="gap-2"
          >
            {isExpanded ? (
              <>
                <ChevronUp className="w-4 h-4" />
                Collapse
              </>
            ) : (
              <>
                <ChevronDown className="w-4 h-4" />
                Expand Details
              </>
            )}
          </Button>
        </div>
        <p className="text-sm text-muted-foreground mt-2">
          Production-grade multi-agent system with intelligent orchestration, real-time communication, and quality assurance
        </p>
      </CardHeader>
      
      <AnimatePresence>
        {isExpanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.3 }}
          >
            <CardContent className="space-y-6 pt-0">
              {/* Architecture Overview */}
              <div>
                <h3 className="font-semibold mb-3 flex items-center gap-2">
                  <Network className="w-4 h-4" />
                  Architecture Overview
                </h3>
                <div className="grid md:grid-cols-2 gap-4">
                  {features.map((feature, idx) => (
                    <motion.div
                      key={idx}
                      initial={{ opacity: 0, y: 10 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: idx * 0.1 }}
                      className="p-4 rounded-lg border bg-card"
                    >
                      <div className="flex items-start gap-3 mb-2">
                        <feature.icon className="w-5 h-5 text-primary flex-shrink-0 mt-0.5" />
                        <div className="flex-1">
                          <h4 className="font-semibold text-sm mb-1">{feature.title}</h4>
                          <p className="text-xs text-muted-foreground mb-2">{feature.description}</p>
                          <ul className="space-y-1">
                            {feature.details.map((detail, i) => (
                              <li key={i} className="text-xs text-muted-foreground flex items-start gap-2">
                                <span className="text-primary mt-1">•</span>
                                <span>{detail}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      </div>
                    </motion.div>
                  ))}
                </div>
              </div>

              {/* Agent Flow */}
              <div>
                <h3 className="font-semibold mb-3 flex items-center gap-2">
                  <GitBranch className="w-4 h-4" />
                  Agent Workflow & Data Flow
                </h3>
                <div className="space-y-3">
                  {agentFlow.map((agent, idx) => (
                    <motion.div
                      key={idx}
                      initial={{ opacity: 0, x: -20 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: idx * 0.1 }}
                      className="p-4 rounded-lg border bg-card"
                    >
                      <div className="flex items-start justify-between mb-2">
                        <div>
                          <div className="flex items-center gap-2 mb-1">
                            <h4 className="font-semibold">{agent.agent}</h4>
                            <Badge variant="outline" className="text-xs">
                              {agent.role}
                            </Badge>
                          </div>
                          <div className="flex flex-wrap gap-2 mb-2">
                            {agent.actions.map((action, i) => (
                              <Badge key={i} variant="secondary" className="text-xs">
                                {action}
                              </Badge>
                            ))}
                          </div>
                        </div>
                      </div>
                      <div className="text-xs text-muted-foreground">
                        <span className="font-semibold">Output:</span> {agent.output}
                      </div>
                    </motion.div>
                  ))}
                </div>
              </div>

              {/* Technical Stack */}
              <div>
                <h3 className="font-semibold mb-3 flex items-center gap-2">
                  <Zap className="w-4 h-4" />
                  Technical Stack
                </h3>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                  {[
                    'LangGraph (Orchestration)',
                    'FastAPI (Backend)',
                    'React + Zustand (Frontend)',
                    'WebSocket (Real-time)',
                    'PostgreSQL (NeonDB)',
                    'Milvus (Vector DB)',
                    'FastEmbed (Embeddings)',
                    'Pydantic (Validation)'
                  ].map((tech, idx) => (
                    <Badge key={idx} variant="outline" className="text-xs justify-center py-2">
                      {tech}
                    </Badge>
                  ))}
                </div>
              </div>

              {/* Key Metrics */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4 p-4 rounded-lg bg-muted/50">
                <div>
                  <div className="text-2xl font-bold text-primary">5</div>
                  <div className="text-xs text-muted-foreground">Specialized Agents</div>
                </div>
                <div>
                  <div className="text-2xl font-bold text-primary">~60s</div>
                  <div className="text-xs text-muted-foreground">Avg Collection Time</div>
                </div>
                <div>
                  <div className="text-2xl font-bold text-primary">4</div>
                  <div className="text-xs text-muted-foreground">Extraction Methods</div>
                </div>
                <div>
                  <div className="text-2xl font-bold text-primary">99%+</div>
                  <div className="text-xs text-muted-foreground">Data Quality</div>
                </div>
              </div>
            </CardContent>
          </motion.div>
        )}
      </AnimatePresence>
    </Card>
  );
};

export default MultiAgentOverview;

