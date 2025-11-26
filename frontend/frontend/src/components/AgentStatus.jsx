import React from 'react';
import { motion } from 'framer-motion';
import { Bot, Search, Shield, Database, Cloud, CheckCircle2, Loader2, Activity } from 'lucide-react';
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
    const isActive = agent.status === 'working';
    const isComplete = agent.status === 'complete';
    const isFailed = agent.status === 'failed';

    return (
        <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3, delay: index * 0.1 }}
            className="relative pl-6 pb-6 last:pb-0"
        >
            {/* Connecting Line */}
            <div className="absolute left-[9px] top-6 bottom-0 w-px bg-zinc-800 last:hidden" />

            {/* Status Dot */}
            <div className={cn(
                "absolute left-0 top-1 w-5 h-5 rounded-full border flex items-center justify-center bg-black z-10 transition-colors duration-300",
                agent.status === 'idle' && "border-zinc-800 text-zinc-600",
                isActive && "border-blue-500 text-blue-500 shadow-[0_0_10px_rgba(59,130,246,0.3)]",
                isComplete && "border-emerald-500 text-emerald-500",
                isFailed && "border-red-500 text-red-500"
            )}>
                <div className={cn(
                    "w-1.5 h-1.5 rounded-full",
                    isActive && "bg-blue-500 animate-pulse",
                    isComplete && "bg-emerald-500",
                    isFailed && "bg-red-500",
                    agent.status === 'idle' && "bg-zinc-700"
                )} />
            </div>

            <div className={cn(
                "rounded-lg p-3 border transition-all duration-300",
                agent.status === 'idle' && "bg-zinc-900/20 border-zinc-800/50 opacity-60",
                isActive && "bg-blue-500/5 border-blue-500/30 shadow-sm",
                isComplete && "bg-emerald-500/5 border-emerald-500/20",
                isFailed && "bg-red-500/5 border-red-500/20"
            )}>
                <div className="flex items-start gap-3">
                    <div className={cn(
                        "p-1.5 rounded-md shrink-0 mt-0.5",
                        agent.status === 'idle' && "bg-zinc-800 text-zinc-500",
                        isActive && "bg-blue-500/10 text-blue-400",
                        isComplete && "bg-emerald-500/10 text-emerald-500",
                        isFailed && "bg-red-500/10 text-red-500"
                    )}>
                        <Icon className="w-3.5 h-3.5" />
                    </div>

                    <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between mb-0.5">
                            <h4 className={cn(
                                "font-medium text-xs capitalize",
                                isActive ? "text-blue-400" : isComplete ? "text-emerald-400" : "text-zinc-400"
                            )}>
                                {name} Agent
                            </h4>
                            {isActive && (
                                <Activity className="w-3 h-3 text-blue-500 animate-pulse" />
                            )}
                        </div>

                        {agent.message && (
                            <p className="text-[11px] text-zinc-400 leading-relaxed mb-1.5 line-clamp-2">
                                {agent.message}
                            </p>
                        )}

                        <div className="flex flex-wrap gap-1.5">
                            {name === 'search' && agent.sourcesFound > 0 && (
                                <span className="text-[9px] px-1.5 py-0.5 rounded-full bg-zinc-800 border border-zinc-700 text-zinc-400">
                                    {agent.sourcesFound} Sources
                                </span>
                            )}

                            {name === 'collector' && agent.recordsCollected > 0 && (
                                <span className="text-[9px] px-1.5 py-0.5 rounded-full bg-zinc-800 border border-zinc-700 text-zinc-400">
                                    {agent.recordsCollected} Records
                                </span>
                            )}

                            {name === 'storage' && agent.avgConfidence > 0 && (
                                <span className="text-[9px] px-1.5 py-0.5 rounded-full bg-zinc-800 border border-zinc-700 text-zinc-400">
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

export const AgentStatus = ({ agents }) => {
    return (
        <div className="space-y-0 my-2">
            {Object.entries(agents).map(([name, agent], index) => (
                <AgentCard key={name} name={name} agent={agent} index={index} />
            ))}
        </div>
    );
};

export default AgentStatus;
