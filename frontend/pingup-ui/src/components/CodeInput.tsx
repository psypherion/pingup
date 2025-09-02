import React, { useState } from 'react';

export const CodeInput: React.FC<{ onSubmit: (code: string) => void }> = ({
  onSubmit,
}) => {
  const [val, setVal] = useState('');
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (val.trim()) {
          onSubmit(val.trim());
          setVal('');
        }
      }}
      className="mt-4"
    >
      <input
        autoFocus
        value={val}
        onChange={(e) => setVal(e.target.value)}
        placeholder="enter secret code…"
        className="bg-black text-green-400 border-green-500 border px-2 py-1 w-64 caret-green-400"
      />
    </form>
  );
};
