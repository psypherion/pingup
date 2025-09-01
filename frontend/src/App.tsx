import React from 'react';
import './App.css';

function App() {
  return (
    <div className="terminal-container">
      <div className="terminal-header">
        <span className="terminal-title">PINGUP v2.0.1</span>
        <span className="terminal-status">[ SECURE MODE ]</span>
      </div>
      <div className="terminal-content">
        <pre>{`
┌─ PINGUP_INITIALIZATION ─────────────────────────┐
│                                                 │
│ > ENCRYPTED EPHEMERAL CHAT SYSTEM               │
│ > MUTUAL CODE VERIFICATION PROTOCOL             │
│ > PERFECT FORWARD SECRECY ENABLED               │
│                                                 │
│ [CREATE_NEW_ROOM] [JOIN_EXISTING] [DOCS]        │
│                                                 │
│ STATUS: READY                                   │
│ ACTIVE_CHANNELS: 0                              │
│                                                 │
└─────────────────────────────────────────────────┘
        `}</pre>
      </div>
    </div>
  );
}

export default App;
