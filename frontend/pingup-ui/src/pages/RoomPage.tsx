import React, { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { connectWS, sendWS } from '../api/ws';
import { TerminalLog } from '../components/TerminalLog';
import { CodeInput } from '../components/CodeInput';
import { Participants } from '../components/Participants';
import { ChatBox } from '../components/ChatBox';
import { useRoom } from '../state/roomStore';

export const RoomPage: React.FC = () => {
  const { roomId } = useParams<{ roomId: string }>();
  const [logs, setLogs] = useState<any[]>([]);
  const [phase, setPhase] = useState<'connecting' | 'waiting' | 'active'>('connecting');
  const [canSend, setCanSend] = useState(false);
  const { count, setCount, max } = useRoom();

  const addLog = (e: unknown) => setLogs((p) => [...p, e]);

  useEffect(() => {
    if (!roomId) return;
    connectWS(
      roomId,
      (msg: any) => {
        addLog(msg);
        if (msg.type === 'crypto_initialized') setCanSend(true);
        if (msg.type === 'system_status')      setPhase('waiting');
        if (msg.type === 'participant_joined') {
          setCount(msg.participant_count);
          setPhase(msg.can_chat ? 'active' : 'waiting');
        }
      },
      () => addLog({ type: 'system', message: 'WS_OPEN', timestamp: new Date().toISOString() }),
      () => addLog({ type: 'system', message: 'WS_CLOSE', timestamp: new Date().toISOString() }),
    );
  }, [roomId]);

  const join    = (code: string) => sendWS({ type: 'join_with_code', code });
  const sendMsg = (txt:  string) => sendWS({ type: 'send_message', content: txt });

  return (
    <div className="terminal">
      <Participants count={count} max={max} active={phase === 'active'} />
      <TerminalLog   items={logs} />
      {phase === 'waiting' && <CodeInput onSubmit={join} />}
      {phase === 'active'  && <ChatBox  onSend={sendMsg} disabled={!canSend} />}
    </div>
  );
};
