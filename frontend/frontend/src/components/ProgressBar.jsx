import React from 'react';
import { Progress } from './ui/progress';
import { Card, CardContent } from './ui/card';
import { formatNumber } from '../lib/utils';

export const ProgressBar = ({ current, max, elapsedTime }) => {
  const percentage = max > 0 ? (current / max) * 100 : 0;

  return (
    <Card>
      <CardContent className="p-4">
        <div className="space-y-2">
          <div className="flex justify-between text-sm">
            <span className="text-muted-foreground">Collection Progress</span>
            <span className="font-semibold">
              {formatNumber(current)} / {formatNumber(max)}
            </span>
          </div>
          <Progress value={percentage} className="h-2" />
          <div className="flex justify-between text-xs text-muted-foreground">
            <span>{percentage.toFixed(1)}% Complete</span>
            {elapsedTime > 0 && <span>Elapsed: {Math.floor(elapsedTime / 60)}m {elapsedTime % 60}s</span>}
          </div>
        </div>
      </CardContent>
    </Card>
  );
};