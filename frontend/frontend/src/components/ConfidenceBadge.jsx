import React from 'react';
import { Badge } from './ui/badge';
import { cn } from '../lib/utils';

export const ConfidenceBadge = ({ confidence }) => {
  const getConfidenceLevel = (conf) => {
    if (conf >= 0.7) return { label: 'High', color: 'bg-success text-success-foreground' };
    if (conf >= 0.4) return { label: 'Medium', color: 'bg-warning text-warning-foreground' };
    return { label: 'Low', color: 'bg-destructive text-destructive-foreground' };
  };

  const { label, color } = getConfidenceLevel(confidence);

  return (
    <Badge className={cn('text-xs', color)}>
      {label} ({(confidence * 100).toFixed(0)}%)
    </Badge>
  );
};