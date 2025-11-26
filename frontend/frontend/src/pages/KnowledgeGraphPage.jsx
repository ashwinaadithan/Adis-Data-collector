import React, { useState, useEffect, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Network, Database, FileText, Layers, ZoomIn, ZoomOut, RefreshCw } from 'lucide-react';
import { collectionAPI } from '../lib/api';
import { toast } from 'sonner';

const NODE_RADIUS = 30;
const CATEGORY_RADIUS = 150;
const RECORD_RADIUS = 300;

export const KnowledgeGraphPage = () => {
    const [nodes, setNodes] = useState([]);
    const [links, setLinks] = useState([]);
    const [isLoading, setIsLoading] = useState(true);
    const [hoveredNode, setHoveredNode] = useState(null);
    const [scale, setScale] = useState(1);
    const containerRef = useRef(null);

    useEffect(() => {
        fetchGraphData();
    }, []);

    const fetchGraphData = async () => {
        setIsLoading(true);
        try {
            // Fetch records (limit to 50 for performance)
            const data = await collectionAPI.browseDatabase({ limit: 50 });
            const records = data.records || [];

            // Process data into nodes and links
            const newNodes = [];
            const newLinks = [];

            // 1. Root Node
            const rootNode = { id: 'root', type: 'root', label: 'Knowledge Base', x: 0, y: 0 };
            newNodes.push(rootNode);

            // 2. Category Nodes
            const categories = [...new Set(records.map(r => r.category || 'Uncategorized'))];
            categories.forEach((cat, i) => {
                const angle = (i / categories.length) * 2 * Math.PI;
                const x = Math.cos(angle) * CATEGORY_RADIUS;
                const y = Math.sin(angle) * CATEGORY_RADIUS;

                newNodes.push({ id: `cat-${cat}`, type: 'category', label: cat, x, y });
                newLinks.push({ source: 'root', target: `cat-${cat}` });
            });

            // 3. Record Nodes
            records.forEach((rec, i) => {
                const catIndex = categories.indexOf(rec.category || 'Uncategorized');
                // Add some randomness/spread within the category sector
                const angleBase = (catIndex / categories.length) * 2 * Math.PI;
                const angleSpread = (Math.random() - 0.5) * 0.5; // Spread +/-
                const angle = angleBase + angleSpread;

                // Vary radius slightly for organic look
                const r = RECORD_RADIUS + (Math.random() * 50);
                const x = Math.cos(angle) * r;
                const y = Math.sin(angle) * r;

                newNodes.push({
                    id: rec.id,
                    type: 'record',
                    label: rec.name || 'Untitled',
                    category: rec.category,
                    x,
                    y,
                    data: rec
                });
                newLinks.push({ source: `cat-${rec.category || 'Uncategorized'}`, target: rec.id });
            });

            setNodes(newNodes);
            setLinks(newLinks);
        } catch (error) {
            toast.error('Failed to load graph data');
            console.error(error);
        } finally {
            setIsLoading(false);
        }
    };

    const handleZoom = (delta) => {
        setScale(prev => Math.min(Math.max(0.5, prev + delta), 2));
    };

    return (
        <div className="h-[calc(100vh-8rem)] flex flex-col space-y-4">
            {/* Header */}
            <div className="flex justify-between items-center px-2">
                <div>
                    <h1 className="text-2xl font-bold flex items-center gap-2">
                        <Network className="w-6 h-6 text-primary" />
                        Knowledge Graph
                    </h1>
                    <p className="text-sm text-muted-foreground">Visualizing relationships between {nodes.length > 0 ? nodes.length - 1 : 0} entities</p>
                </div>
                <div className="flex gap-2">
                    <button onClick={() => handleZoom(-0.1)} className="p-2 rounded-lg bg-secondary hover:bg-secondary/80">
                        <ZoomOut className="w-4 h-4" />
                    </button>
                    <button onClick={() => handleZoom(0.1)} className="p-2 rounded-lg bg-secondary hover:bg-secondary/80">
                        <ZoomIn className="w-4 h-4" />
                    </button>
                    <button onClick={fetchGraphData} className="p-2 rounded-lg bg-secondary hover:bg-secondary/80">
                        <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
                    </button>
                </div>
            </div>

            {/* Graph Container */}
            <div
                ref={containerRef}
                className="flex-1 glass-panel rounded-xl overflow-hidden relative flex items-center justify-center bg-black/20"
            >
                {isLoading && nodes.length === 0 ? (
                    <div className="flex flex-col items-center gap-4">
                        <div className="w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin" />
                        <p className="text-muted-foreground">Generating Graph...</p>
                    </div>
                ) : (
                    <motion.div
                        className="w-full h-full flex items-center justify-center cursor-grab active:cursor-grabbing"
                        drag
                        dragConstraints={containerRef}
                    >
                        <motion.div
                            style={{ scale }}
                            className="relative w-[800px] h-[800px] flex items-center justify-center"
                        >
                            <svg className="absolute inset-0 w-full h-full pointer-events-none overflow-visible">
                                {links.map((link, i) => {
                                    const source = nodes.find(n => n.id === link.source);
                                    const target = nodes.find(n => n.id === link.target);
                                    if (!source || !target) return null;

                                    return (
                                        <motion.line
                                            key={i}
                                            initial={{ pathLength: 0, opacity: 0 }}
                                            animate={{ pathLength: 1, opacity: 0.2 }}
                                            transition={{ duration: 1, delay: i * 0.01 }}
                                            x1={400 + source.x}
                                            y1={400 + source.y}
                                            x2={400 + target.x}
                                            y2={400 + target.y}
                                            stroke="currentColor"
                                            strokeWidth="1"
                                            className="text-muted-foreground"
                                        />
                                    );
                                })}
                            </svg>

                            {nodes.map((node, i) => (
                                <motion.div
                                    key={node.id}
                                    initial={{ scale: 0, opacity: 0 }}
                                    animate={{ scale: 1, opacity: 1 }}
                                    transition={{ duration: 0.5, delay: i * 0.02 }}
                                    className="absolute"
                                    style={{
                                        left: 400 + node.x,
                                        top: 400 + node.y,
                                        x: '-50%',
                                        y: '-50%'
                                    }}
                                    onMouseEnter={() => setHoveredNode(node)}
                                    onMouseLeave={() => setHoveredNode(null)}
                                >
                                    <div className={`
                    relative flex items-center justify-center rounded-full shadow-lg transition-all duration-300
                    ${node.type === 'root' ? 'w-16 h-16 bg-primary text-primary-foreground z-30' :
                                            node.type === 'category' ? 'w-12 h-12 bg-secondary text-secondary-foreground z-20 border border-border' :
                                                'w-3 h-3 bg-muted-foreground/50 hover:bg-primary hover:scale-150 z-10'}
                  `}>
                                        {node.type === 'root' && <Database className="w-8 h-8" />}
                                        {node.type === 'category' && <Layers className="w-6 h-6" />}

                                        {/* Tooltip */}
                                        <AnimatePresence>
                                            {hoveredNode?.id === node.id && (
                                                <motion.div
                                                    initial={{ opacity: 0, y: 10, scale: 0.9 }}
                                                    animate={{ opacity: 1, y: 0, scale: 1 }}
                                                    exit={{ opacity: 0, y: 10, scale: 0.9 }}
                                                    className="absolute top-full mt-2 bg-popover text-popover-foreground px-3 py-2 rounded-lg shadow-xl border border-border text-xs whitespace-nowrap z-50 pointer-events-none"
                                                >
                                                    <p className="font-semibold">{node.label}</p>
                                                    {node.type === 'record' && (
                                                        <p className="text-muted-foreground opacity-80">{node.category}</p>
                                                    )}
                                                </motion.div>
                                            )}
                                        </AnimatePresence>
                                    </div>

                                    {/* Label for Categories */}
                                    {node.type === 'category' && (
                                        <div className="absolute top-full mt-2 left-1/2 -translate-x-1/2 text-xs font-medium text-muted-foreground whitespace-nowrap">
                                            {node.label}
                                        </div>
                                    )}
                                </motion.div>
                            ))}
                        </motion.div>
                    </motion.div>
                )}
            </div>
        </div>
    );
};

export default KnowledgeGraphPage;
