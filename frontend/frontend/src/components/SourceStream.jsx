import React, { useEffect, useRef, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Globe, CheckCircle2, Loader2, ExternalLink, Search, ChevronDown } from 'lucide-react';
import { cn } from '../lib/utils';

export const SourceStream = ({ sources = [] }) => {
    const scrollRef = useRef(null);
    const [expandedSources, setExpandedSources] = useState(new Set());

    useEffect(() => {
        if (scrollRef.current) {
            scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
        }
    }, [sources]);

    const toggleExpand = (index) => {
        const newExpanded = new Set(expandedSources);
        if (newExpanded.has(index)) {
            newExpanded.delete(index);
        } else {
            newExpanded.add(index);
        }
        setExpandedSources(newExpanded);
    };

    return (
        <div className="w-full max-w-2xl mx-auto mt-4 mb-6">
            <div className="bg-zinc-900/50 border border-zinc-800 rounded-lg overflow-hidden">
                <div className="px-4 py-2 border-b border-zinc-800 bg-zinc-900/80 flex items-center justify-between">
                    <div className="flex items-center gap-2 text-xs font-medium text-zinc-400">
                        <Search className="w-3.5 h-3.5" />
                        <span>Sources Discovered</span>
                    </div>
                    <span className="text-[10px] bg-zinc-800 text-zinc-400 px-2 py-0.5 rounded-full">
                        {sources.length} sources
                    </span>
                </div>

                <div
                    ref={scrollRef}
                    className="max-h-[300px] overflow-y-auto p-2 space-y-1 custom-scrollbar"
                >
                    <AnimatePresence initial={false}>
                        {sources.length === 0 ? (
                            <motion.div
                                initial={{ opacity: 0 }}
                                animate={{ opacity: 1 }}
                                className="text-center py-8 text-zinc-600 text-xs italic"
                            >
                                Searching for relevant sources...
                            </motion.div>
                        ) : (
                            sources.map((source, index) => {
                                const isExpanded = expandedSources.has(index);
                                const hasSnippet = source.snippet && source.snippet.length > 0;

                                return (
                                    <motion.div
                                        key={source.url || index}
                                        initial={{ opacity: 0, x: -10 }}
                                        animate={{ opacity: 1, x: 0 }}
                                        transition={{ duration: 0.2 }}
                                        className="group rounded-md overflow-hidden border border-transparent hover:border-zinc-800 transition-all"
                                    >
                                        <div className="flex items-center gap-3 p-2 hover:bg-zinc-800/50 transition-colors">
                                            <div className="shrink-0">
                                                {source.status === 'verified' ? (
                                                    <CheckCircle2 className="w-4 h-4 text-emerald-500" />
                                                ) : source.status === 'failed' ? (
                                                    <div className="w-4 h-4 rounded-full border border-red-500/30 bg-red-500/10 flex items-center justify-center">
                                                        <span className="text-[10px] text-red-500">!</span>
                                                    </div>
                                                ) : (
                                                    <Loader2 className="w-4 h-4 text-blue-500 animate-spin" />
                                                )}
                                            </div>

                                            <div className="flex-1 min-w-0">
                                                <div className="flex items-center gap-1.5">
                                                    <a
                                                        href={source.url}
                                                        target="_blank"
                                                        rel="noopener noreferrer"
                                                        onClick={(e) => e.stopPropagation()}
                                                        className="flex items-center gap-1.5 text-sm text-zinc-300 hover:text-blue-400 transition-colors truncate"
                                                    >
                                                        <Globe className="w-3 h-3 opacity-50" />
                                                        <span className="truncate">{source.title || new URL(source.url).hostname}</span>
                                                        <ExternalLink className="w-3 h-3 opacity-0 group-hover:opacity-50 transition-opacity" />
                                                    </a>
                                                </div>
                                                {!isExpanded && hasSnippet && (
                                                    <p className="text-[10px] text-zinc-500 truncate mt-0.5 pl-5">
                                                        {source.snippet}
                                                    </p>
                                                )}
                                            </div>

                                            <div className="shrink-0 flex items-center gap-2">
                                                <div className="text-[10px] font-medium">
                                                    {source.status === 'verified' && (
                                                        <span className="text-emerald-500/80">Verified</span>
                                                    )}
                                                    {source.status === 'processing' && (
                                                        <span className="text-blue-500/80">Reading...</span>
                                                    )}
                                                </div>

                                                {hasSnippet && (
                                                    <button
                                                        onClick={() => toggleExpand(index)}
                                                        className="p-1 rounded hover:bg-zinc-700/50 transition-colors"
                                                    >
                                                        <ChevronDown
                                                            className={cn(
                                                                "w-3.5 h-3.5 text-zinc-500 transition-transform",
                                                                isExpanded && "rotate-180"
                                                            )}
                                                        />
                                                    </button>
                                                )}
                                            </div>
                                        </div>

                                        <AnimatePresence>
                                            {isExpanded && hasSnippet && (
                                                <motion.div
                                                    initial={{ height: 0, opacity: 0 }}
                                                    animate={{ height: 'auto', opacity: 1 }}
                                                    exit={{ height: 0, opacity: 0 }}
                                                    transition={{ duration: 0.2 }}
                                                    className="px-2 pb-2 overflow-hidden"
                                                >
                                                    <div className="pl-9 pr-2 pt-1">
                                                        <p className="text-[11px] text-zinc-400 leading-relaxed bg-zinc-900/50 p-2 rounded border border-zinc-800">
                                                            {source.snippet}
                                                        </p>
                                                    </div>
                                                </motion.div>
                                            )}
                                        </AnimatePresence>
                                    </motion.div>
                                );
                            })
                        )}
                    </AnimatePresence>
                </div>
            </div>
        </div>
    );
};

export default SourceStream;
