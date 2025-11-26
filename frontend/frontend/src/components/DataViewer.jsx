import React, { useState } from 'react';
import { Table, FileJson, FileText, Download, Copy, Check } from 'lucide-react';
import { cn } from '../lib/utils';
import { toast } from 'sonner';

export const DataViewer = ({ data = [] }) => {
    const [view, setView] = useState('table'); // 'table', 'json', 'csv'
    const [copied, setCopied] = useState(false);

    if (!data || data.length === 0) return null;

    // Extract all unique keys from data for table headers
    const allKeys = Array.from(new Set(data.flatMap(item =>
        item.record?.fields ? Object.keys(item.record.fields) : []
    )));

    // Prioritize common fields
    const priorityKeys = ['name', 'title', 'price', 'cost', 'description', 'specs'];
    const sortedKeys = [
        ...priorityKeys.filter(k => allKeys.includes(k)),
        ...allKeys.filter(k => !priorityKeys.includes(k))
    ];

    const handleCopy = (text) => {
        navigator.clipboard.writeText(text);
        setCopied(true);
        toast.success('Copied to clipboard');
        setTimeout(() => setCopied(false), 2000);
    };

    const downloadCSV = () => {
        const headers = sortedKeys.join(',');
        const rows = data.map(item => {
            const fields = item.record?.fields || {};
            return sortedKeys.map(key => {
                const val = fields[key] || '';
                // Escape quotes and wrap in quotes if contains comma
                const escaped = String(val).replace(/"/g, '""');
                return `"${escaped}"`;
            }).join(',');
        }).join('\n');

        const csvContent = `${headers}\n${rows}`;
        const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.setAttribute('href', url);
        link.setAttribute('download', 'collected_data.csv');
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    };

    return (
        <div className="w-full mt-6 border border-zinc-800 rounded-xl overflow-hidden bg-zinc-900/30">
            {/* Header / Tabs */}
            <div className="flex items-center justify-between px-4 py-3 border-b border-zinc-800 bg-zinc-900/50">
                <div className="flex items-center gap-1 bg-zinc-900 p-1 rounded-lg border border-zinc-800">
                    <button
                        onClick={() => setView('table')}
                        className={cn(
                            "flex items-center gap-2 px-3 py-1.5 rounded-md text-xs font-medium transition-all",
                            view === 'table' ? "bg-zinc-800 text-white shadow-sm" : "text-zinc-400 hover:text-zinc-300"
                        )}
                    >
                        <Table className="w-3.5 h-3.5" />
                        Table
                    </button>
                    <button
                        onClick={() => setView('json')}
                        className={cn(
                            "flex items-center gap-2 px-3 py-1.5 rounded-md text-xs font-medium transition-all",
                            view === 'json' ? "bg-zinc-800 text-white shadow-sm" : "text-zinc-400 hover:text-zinc-300"
                        )}
                    >
                        <FileJson className="w-3.5 h-3.5" />
                        JSON
                    </button>
                    <button
                        onClick={() => setView('csv')}
                        className={cn(
                            "flex items-center gap-2 px-3 py-1.5 rounded-md text-xs font-medium transition-all",
                            view === 'csv' ? "bg-zinc-800 text-white shadow-sm" : "text-zinc-400 hover:text-zinc-300"
                        )}
                    >
                        <FileText className="w-3.5 h-3.5" />
                        CSV
                    </button>
                </div>

                <div className="flex items-center gap-2">
                    <button
                        onClick={downloadCSV}
                        className="flex items-center gap-2 px-3 py-1.5 text-xs font-medium text-zinc-400 hover:text-white hover:bg-zinc-800 rounded-md transition-colors"
                    >
                        <Download className="w-3.5 h-3.5" />
                        Export CSV
                    </button>
                </div>
            </div>

            {/* Content */}
            <div className="relative">
                {view === 'table' && (
                    <div className="overflow-x-auto">
                        <table className="w-full text-left text-sm">
                            <thead className="bg-zinc-900/50 text-zinc-400 text-xs uppercase font-medium">
                                <tr>
                                    {sortedKeys.map(key => (
                                        <th key={key} className="px-4 py-3 whitespace-nowrap border-b border-zinc-800">
                                            {key}
                                        </th>
                                    ))}
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-zinc-800">
                                {data.map((item, idx) => (
                                    <tr key={idx} className="hover:bg-zinc-800/30 transition-colors">
                                        {sortedKeys.map(key => (
                                            <td key={key} className="px-4 py-3 text-zinc-300 max-w-[300px] truncate">
                                                {item.record?.fields?.[key] || <span className="text-zinc-600">-</span>}
                                            </td>
                                        ))}
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}

                {view === 'json' && (
                    <div className="relative group">
                        <button
                            onClick={() => handleCopy(JSON.stringify(data.map(d => d.record?.fields), null, 2))}
                            className="absolute right-4 top-4 p-2 bg-zinc-800 text-zinc-400 rounded-md opacity-0 group-hover:opacity-100 transition-opacity hover:text-white"
                        >
                            {copied ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
                        </button>
                        <pre className="p-4 overflow-x-auto text-xs font-mono text-zinc-300 bg-black/20 max-h-[500px] custom-scrollbar">
                            {JSON.stringify(data.map(d => d.record?.fields), null, 2)}
                        </pre>
                    </div>
                )}

                {view === 'csv' && (
                    <div className="relative group">
                        <button
                            onClick={() => {
                                const headers = sortedKeys.join(',');
                                const rows = data.map(item => {
                                    const fields = item.record?.fields || {};
                                    return sortedKeys.map(key => {
                                        const val = fields[key] || '';
                                        const escaped = String(val).replace(/"/g, '""');
                                        return `"${escaped}"`;
                                    }).join(',');
                                }).join('\n');
                                handleCopy(`${headers}\n${rows}`);
                            }}
                            className="absolute right-4 top-4 p-2 bg-zinc-800 text-zinc-400 rounded-md opacity-0 group-hover:opacity-100 transition-opacity hover:text-white"
                        >
                            {copied ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
                        </button>
                        <pre className="p-4 overflow-x-auto text-xs font-mono text-zinc-300 bg-black/20 max-h-[500px] custom-scrollbar whitespace-pre">
                            {sortedKeys.join(',')}
                            {'\n'}
                            {data.map(item => {
                                const fields = item.record?.fields || {};
                                return sortedKeys.map(key => {
                                    const val = fields[key] || '';
                                    const escaped = String(val).replace(/"/g, '""');
                                    return `"${escaped}"`;
                                }).join(',');
                            }).join('\n')}
                        </pre>
                    </div>
                )}
            </div>

            <div className="px-4 py-2 border-t border-zinc-800 bg-zinc-900/30 text-xs text-zinc-500 flex justify-between">
                <span>{data.length} records found</span>
                <span>Generated by ADIS Agents</span>
            </div>
        </div>
    );
};

export default DataViewer;
