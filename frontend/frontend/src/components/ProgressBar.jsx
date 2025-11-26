import React from 'react';
import { motion } from 'framer-motion';
import { formatNumber } from '../lib/utils';

export const ProgressBar = ({ current, max, elapsedTime }) => {
  const percentage = Math.min(100, max > 0 ? (current / max) * 100 : 0);

  return (
    <div className="space-y-4">
      <div className="h-4 bg-white/5 rounded-full overflow-hidden border border-white/10 relative">
        <motion.div
          className="absolute top-0 left-0 h-full bg-gradient-to-r from-blue-500 to-emerald-500"
          initial={{ width: 0 }}
          animate={{ width: `${percentage}%` }}
          transition={{ duration: 0.5, ease: "easeOut" }}
        >
          {/* Glow effect */}
          <div className="absolute top-0 right-0 h-full w-4 bg-white/50 blur-[4px]" />
        </motion.div>
      </div>

      <div className="flex justify-between items-center text-xs font-mono">
        <div className="flex items-center gap-2">
          <div className={`w-2 h-2 rounded-full ${percentage === 100 ? 'bg-emerald-500' : 'bg-blue-500 animate-pulse'}`} />
          <span className="text-white/70">
            {percentage === 100 ? 'COMPLETE' : 'PROCESSING'}
          </span>
        </div>
        <div className="text-white/50">
          {elapsedTime > 0 && <span>T+{Math.floor(elapsedTime / 60)}m {elapsedTime % 60}s</span>}
        </div>
      </div>
    </div>
  );
};