import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { RoomProvider } from './state/roomStore';
import { RoomPage } from './pages/RoomPage';

export default function App() {
  return (
    <BrowserRouter>
      <RoomProvider>
        <Routes>
          <Route path="/r/:roomId" element={<RoomPage />} />
          <Route path="*" element={<Navigate to="/r/demo" replace />} />
        </Routes>
      </RoomProvider>
    </BrowserRouter>
  );
}
