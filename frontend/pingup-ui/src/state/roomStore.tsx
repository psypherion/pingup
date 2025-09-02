import React, {
  createContext,
  useContext,
  useState,
  ReactNode,
} from 'react';

interface RoomCtx {
  count: number;
  max: number;
  setCount: (n: number) => void;
}

const Ctx = createContext<RoomCtx | null>(null);

export const RoomProvider: React.FC<{ children: ReactNode }> = ({
  children,
}) => {
  const [count, setCount] = useState(0);
  const max = 10;
  return (
    <Ctx.Provider value={{ count, max, setCount }}>{children}</Ctx.Provider>
  );
};

export const useRoom = (): RoomCtx => {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error('useRoom must be used within RoomProvider');
  return ctx;
};
