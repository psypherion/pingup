import React from 'react';

interface LogEvent {
  type: string;
  message?: string;
  system_message?: string;
  timestamp?: string;
  [k: string]: unknown;
}

export const TerminalLog: React.FC<{ items: LogEvent[] }> = ({ items }) => (
  <pre className="bg-black text-green-400 p-4 h-80 overflow-y-auto">
    {items.map((e, i) => (
      <div key={i}>
        {e.timestamp?.slice(11, 19)} ▸ {e.type.toUpperCase()} –{' '}
        {e.message ?? e.system_message ?? JSON.stringify(e).slice(0, 60)}
      </div>
    ))}
  </pre>
);
