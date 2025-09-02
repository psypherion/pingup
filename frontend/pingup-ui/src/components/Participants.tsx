import React from 'react';

export const Participants: React.FC<{
  count: number;
  max: number;
  active: boolean;
}> = ({ count, max, active }) => {
  const bar = '▓'.repeat(count) + '░'.repeat(max - count);
  return (
    <div className="my-2">
      PARTICIPANTS [{count}/{max}] {bar}{' '}
      {active && <span className="ml-2 text-green-500">🔒 SECURED</span>}
    </div>
  );
};
