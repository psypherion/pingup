import React, { useState } from 'react';

export const ChatBox: React.FC<{
  onSend: (txt: string) => void;
  disabled?: boolean;
}> = ({ onSend, disabled }) => {
  const [txt, setTxt] = useState('');
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (!disabled && txt.trim()) {
          onSend(txt.trim());
          setTxt('');
        }
      }}
      className="flex mt-4"
    >
      <input
        value={txt}
        onChange={(e) => setTxt(e.target.value)}
        className="flex-1 bg-black text-green-400 border-green-500 border px-2 py-1 caret-green-400"
      />
      <button
        disabled={disabled}
        className={`ml-2 border px-4 text-green-400 ${disabled ? 'opacity-40' : ''}`}
      >
        send
      </button>
    </form>
  );
};
