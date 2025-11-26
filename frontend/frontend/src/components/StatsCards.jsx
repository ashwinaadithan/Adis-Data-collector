import React from 'react';
import { Database, FileText, Layers, Clock, ArrowUpRight } from 'lucide-react';
import { motion } from 'framer-motion';
import { formatNumber } from '../lib/utils';

export const StatsCard = ({ title, value, icon: Icon, trend, isLoading, index }) => {
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, delay: index * 0.05 }}
      className="glass-panel rounded-xl p-6 relative overflow-hidden group"
    >
      <div className="flex items-center justify-between mb-4">
        <div className="p-2 rounded-lg bg-secondary text-primary">
          <Icon className="w-5 h-5" />
        </div>
        {trend && (
          <div className="flex items-center gap-1 text-xs font-medium text-emerald-500 bg-emerald-500/10 px-2 py-1 rounded-full">
            <ArrowUpRight className="w-3 h-3" />
            <span>{trend}%</span>
          </div>
        )}
      </div>

      <div>
        <h3 className="text-2xl font-semibold tracking-tight">
          {isLoading ? (
            <span className="animate-pulse opacity-50">--</span>
          ) : (
            formatNumber(value)
          )}
        </h3>
        <p className="text-sm text-muted-foreground mt-1">{title}</p>
      </div>
    </motion.div>
  );
};

export const StatsCards = ({ stats, isLoading }) => {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <StatsCard
        index={0}
        title="Total Records"
        value={stats?.total_records || 0}
        icon={Database}
        trend={12}
        isLoading={isLoading}
      />
      <StatsCard
        index={1}
        title="Active Embeddings"
        value={stats?.total_vectors || 0}
        icon={Layers}
        trend={8}
        isLoading={isLoading}
      />
      <StatsCard
        index={2}
        title="Collections"
        value={stats?.total_collections || 0}
        icon={FileText}
        trend={15}
        isLoading={isLoading}
      />
      <StatsCard
        index={3}
        title="System Uptime (h)"
        value={stats?.uptime_hours || 0}
        icon={Clock}
        isLoading={isLoading}
      />
    </div>
  );
};