
import { useEffect, useState, useRef } from 'react';
import './index.css';

interface Message {
  role: 'user' | 'nami';
  text: string;
  timestamp: string;
}

interface AppState {
  status: 'IDLE' | 'LISTENING' | 'TRANSCRIBING' | 'THINKING' | 'ACTING' | 'ERROR' | 'SPEAKING';
  transcript: Message[];
}

function App() {
  const [status, setStatus] = useState<AppState['status']>('IDLE');
  const [messages, setMessages] = useState<Message[]>([]);
  const ws = useRef<WebSocket | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Connect to WebSocket
    const connect = () => {
      ws.current = new WebSocket('ws://localhost:8000/ws');

      ws.current.onopen = () => {
        console.log('Connected to Nami UI Server');
      };

      ws.current.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);

          if (data.status) {
            setStatus(data.status);
          }

          if (data.transcript) {
            setMessages(data.transcript);
          }

          // Append single message update if provided (optimization)
          if (data.newMessage) {
            setMessages(prev => [...prev, data.newMessage]);
          }

        } catch (e) {
          console.error('Error parsing WS message', e);
        }
      };

      ws.current.onclose = () => {
        console.log('Disconnected. Retrying in 3s...');
        setTimeout(connect, 3000);
      };
    };

    connect();

    return () => {
      ws.current?.close();
    };
  }, []);

  // Auto-scroll
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  return (
    <div className="container">
      {/* Header / Top Bar */}
      <div style={{ display: 'flex', justifyContent: 'space-between', opacity: 0.5, marginBottom: '2rem' }}>
        <span>NAMI ASSISTANT</span>
        <span>{new Date().toLocaleTimeString()}</span>
      </div>

      {/* Main Status Orb */}
      <div className={`status-indicator status-${status}`}>
        {status}
      </div>

      {/* Transcript Log */}
      <div className="glass transcript-box" ref={scrollRef}>
        {messages.length === 0 && (
          <div style={{ textAlign: 'center', color: '#666', marginTop: '2rem' }}>
            Waiting for wake word...
          </div>
        )}
        {messages.map((msg, idx) => (
          <div key={idx} className={`message ${msg.role}`}>
            <div style={{ fontSize: '0.75rem', opacity: 0.5, marginBottom: '2px' }}>
              {msg.role.toUpperCase()}
            </div>
            {msg.text}
          </div>
        ))}
      </div>

      {/* Chat Input Footer */}
      <div style={{
        position: 'fixed',
        bottom: 0,
        left: 0,
        right: 0,
        padding: '1rem',
        background: 'rgba(255, 255, 255, 0.1)',
        backdropFilter: 'blur(10px)',
        display: 'flex',
        gap: '10px'
      }}>
        <input
          type="text"
          placeholder="Type a command..."
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              const target = e.target as HTMLInputElement;
              if (target.value.trim()) {
                fetch('http://localhost:8000/api/chat/send', {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ text: target.value.trim() })
                });
                target.value = '';
              }
            }
          }}
          style={{
            flex: 1,
            padding: '10px',
            borderRadius: '5px',
            border: 'none',
            outline: 'none',
            background: 'rgba(0,0,0,0.2)',
            color: 'white'
          }}
        />
      </div>

      {/* Footer */}
      <div style={{ textAlign: 'center', marginTop: '1rem', fontSize: '0.8rem', color: '#444', marginBottom: '4rem' }}>
        Nami V1.0
      </div>
    </div>
  );
}

export default App;
