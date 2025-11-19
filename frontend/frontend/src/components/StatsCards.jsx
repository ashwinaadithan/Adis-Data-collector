import React from 'react';
import { Card, CardContent } from './ui/card';
import { Database, FileText, Layers, Clock } from 'lucide-react';
import { motion } from 'framer-motion';
import { formatNumber } from '../lib/utils';

export const StatsCard = ({ title, value, icon: Icon, trend, isLoading }) => {
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
    >
      <Card className="bg-card border-border hover:border-primary/50 smooth-transition">
        <CardContent className="p-6">
          <div className="flex items-center justify-between">
            <div className="space-y-1">
              <p className="text-sm text-muted-foreground">{title}</p>
              <p className="text-3xl font-heading font-bold text-foreground">
                {isLoading ? (
                  <span className="animate-pulse">--</span>
                ) : (
                  formatNumber(value)
                )}
              </p>
              {trend && (
                <p className="text-xs text-muted-foreground">+{trend}% from last hour</p>
              )}
            </div>
            <div className="w-12 h-12 rounded-lg bg-primary/10 flex items-center justify-center">
              <Icon className="w-6 h-6 text-primary" />
            </div>
          </div>
        </CardContent>
      </Card>
    </motion.div>
  );
};

export const StatsCards = ({ stats, isLoading }) => {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
      <StatsCard
        title="Total Records"
        value={stats?.total_records || 0}
        icon={Database}
        trend={12}
        isLoading={isLoading}
      />
      <StatsCard
        title="Vector Embeddings"
        value={stats?.total_vectors || 0}
        icon={Layers}
        trend={8}
        isLoading={isLoading}
      />
      <StatsCard
        title="Collections"
        value={stats?.total_collections || 0}
        icon={FileText}
        trend={15}
        isLoading={isLoading}
      />
      <StatsCard
        title="Uptime (hrs)"
        value={stats?.uptime_hours || 0}
        icon={Clock}
        isLoading={isLoading}
      />
    </div>
  );
};