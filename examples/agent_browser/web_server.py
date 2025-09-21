# -*- coding: utf-8 -*-
"""FastAPI Server for Browser Agent Web UI"""
import asyncio
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from typing import Dict, Optional
import json
import logging

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Browser Agent UI")

# Store active WebSocket connections
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
        self.message_queues: Dict[str, asyncio.Queue] = {}
        self.input_events: Dict[str, asyncio.Event] = {}
    
    async def connect(self, websocket: WebSocket, session_id: str):
        """Connect a new WebSocket client."""
        await websocket.accept()
        self.active_connections[session_id] = websocket
        self.message_queues[session_id] = asyncio.Queue()
        self.input_events[session_id] = asyncio.Event()
        logger.info(f"WebSocket connected for session: {session_id}")
    
    def disconnect(self, session_id: str):
        """Disconnect a WebSocket client."""
        if session_id in self.active_connections:
            del self.active_connections[session_id]
        if session_id in self.message_queues:
            del self.message_queues[session_id]
        if session_id in self.input_events:
            del self.input_events[session_id]
        logger.info(f"WebSocket disconnected for session: {session_id}")
    
    async def send_message(self, session_id: str, message: dict):
        """Send a message to a specific session."""
        if session_id in self.active_connections:
            try:
                await self.active_connections[session_id].send_json(message)
            except Exception as e:
                logger.error(f"Error sending message to {session_id}: {e}")
                self.disconnect(session_id)
    
    async def broadcast(self, message: dict):
        """Broadcast a message to all connected clients."""
        for session_id in list(self.active_connections.keys()):
            await self.send_message(session_id, message)
    
    def get_websocket(self, session_id: str) -> Optional[WebSocket]:
        """Get WebSocket connection for a session."""
        return self.active_connections.get(session_id)

manager = ConnectionManager()

@app.get("/")
async def get_ui():
    """Serve the main UI page."""
    html_content = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Browser Agent - AI Assistant</title>
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
        <style>
            :root {
                --bg-primary: #0f0f0f;
                --bg-secondary: #1a1a1a;
                --bg-tertiary: #262626;
                --text-primary: #ffffff;
                --text-secondary: #a3a3a3;
                --text-muted: #737373;
                --border: #404040;
                --accent: #2563eb;
                --accent-hover: #1d4ed8;
                --success: #10b981;
                --warning: #f59e0b;
                --danger: #ef4444;
                --user-bg: #1e40af;
                --agent-bg: #059669;
                --system-bg: #dc2626;
            }

            * {
                box-sizing: border-box;
                margin: 0;
                padding: 0;
            }

            body {
                font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
                background: var(--bg-primary);
                color: var(--text-primary);
                height: 100vh;
                overflow: hidden;
            }

            .app {
                display: flex;
                flex-direction: column;
                height: 100vh;
                max-width: 1200px;
                margin: 0 auto;
                background: var(--bg-secondary);
                border-left: 1px solid var(--border);
                border-right: 1px solid var(--border);
            }

            .header {
                background: var(--bg-tertiary);
                padding: 1rem 1.5rem;
                border-bottom: 1px solid var(--border);
                display: flex;
                align-items: center;
                gap: 0.75rem;
                box-shadow: 0 1px 3px rgba(0, 0, 0, 0.3);
                justify-content: space-between;
            }

            .header-left {
                display: flex;
                align-items: center;
                gap: 0.75rem;
            }

            .header h1 {
                font-size: 1.25rem;
                font-weight: 600;
                color: var(--text-primary);
            }

            .header-actions {
                display: flex;
                align-items: center;
                gap: 0.5rem;
            }

            .stop-btn {
                background: var(--danger);
                border: none;
                border-radius: 0.5rem;
                padding: 0.5rem 0.875rem;
                color: white;
                font-size: 0.825rem;
                font-weight: 500;
                cursor: pointer;
                transition: all 0.2s ease;
                display: flex;
                align-items: center;
                gap: 0.375rem;
            }

            .stop-btn:hover:not(:disabled) {
                background: #dc2626;
                transform: translateY(-1px);
            }

            .stop-btn:disabled {
                background: var(--border);
                cursor: not-allowed;
                transform: none;
                opacity: 0.6;
            }

            .stop-btn svg {
                width: 14px;
                height: 14px;
                fill: currentColor;
            }

            .status-indicator {
                width: 8px;
                height: 8px;
                border-radius: 50%;
                background: var(--danger);
                animation: pulse 2s infinite;
            }

            .status-indicator.connected {
                background: var(--success);
                animation: none;
            }

            @keyframes pulse {
                0%, 100% { opacity: 1; }
                50% { opacity: 0.5; }
            }

            .chat-container {
                flex: 1;
                overflow-y: auto;
                padding: 1rem;
                display: flex;
                flex-direction: column;
                gap: 1rem;
                scroll-behavior: smooth;
            }

            .chat-container::-webkit-scrollbar {
                width: 6px;
            }

            .chat-container::-webkit-scrollbar-track {
                background: var(--bg-secondary);
            }

            .chat-container::-webkit-scrollbar-thumb {
                background: var(--border);
                border-radius: 3px;
            }

            .message {
                display: flex;
                gap: 0.75rem;
                max-width: 80%;
                animation: messageSlideIn 0.3s ease-out;
            }

            @keyframes messageSlideIn {
                from {
                    opacity: 0;
                    transform: translateY(10px);
                }
                to {
                    opacity: 1;
                    transform: translateY(0);
                }
            }

            .message.user {
                align-self: flex-end;
                flex-direction: row-reverse;
            }

            .message.system {
                align-self: center;
                max-width: 100%;
                opacity: 0.8;
            }

            .message-avatar {
                width: 32px;
                height: 32px;
                border-radius: 50%;
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: 0.875rem;
                font-weight: 500;
                flex-shrink: 0;
            }

            .message.user .message-avatar {
                background: var(--user-bg);
            }

            .message.agent .message-avatar {
                background: var(--agent-bg);
            }

            .message.system .message-avatar {
                background: var(--system-bg);
            }

            .message-content {
                background: var(--bg-tertiary);
                padding: 0.875rem 1rem;
                border-radius: 1rem;
                border: 1px solid var(--border);
                font-size: 0.925rem;
                line-height: 1.5;
                word-wrap: break-word;
            }

            .message.user .message-content {
                background: var(--user-bg);
                border-color: var(--user-bg);
            }

            .input-container {
                padding: 1rem 1.5rem;
                border-top: 1px solid var(--border);
                background: var(--bg-tertiary);
                display: flex;
                gap: 0.75rem;
                align-items: flex-end;
            }

            .input-wrapper {
                flex: 1;
                position: relative;
            }

            .input-box {
                width: 100%;
                background: var(--bg-secondary);
                border: 1px solid var(--border);
                border-radius: 0.75rem;
                padding: 0.875rem 1rem;
                color: var(--text-primary);
                font-size: 0.925rem;
                font-family: inherit;
                resize: none;
                min-height: 44px;
                max-height: 120px;
                transition: border-color 0.2s ease;
            }

            .input-box:focus {
                outline: none;
                border-color: var(--accent);
                box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.1);
            }

            .input-box::placeholder {
                color: var(--text-muted);
            }

            .send-btn {
                background: var(--accent);
                border: none;
                border-radius: 0.75rem;
                width: 44px;
                height: 44px;
                display: flex;
                align-items: center;
                justify-content: center;
                cursor: pointer;
                transition: all 0.2s ease;
                flex-shrink: 0;
            }

            .send-btn:hover:not(:disabled) {
                background: var(--accent-hover);
                transform: translateY(-1px);
            }

            .send-btn:disabled {
                background: var(--border);
                cursor: not-allowed;
                transform: none;
            }

            .send-btn svg {
                width: 18px;
                height: 18px;
                fill: currentColor;
            }

            .status-bar {
                background: var(--bg-primary);
                padding: 0.5rem 1.5rem;
                font-size: 0.825rem;
                color: var(--text-secondary);
                border-top: 1px solid var(--border);
                display: flex;
                align-items: center;
                gap: 0.5rem;
            }

            .typing-indicator {
                display: none;
                align-items: center;
                gap: 0.5rem;
                padding: 0.5rem 0;
            }

            .typing-indicator.active {
                display: flex;
            }

            .typing-dots {
                display: flex;
                gap: 2px;
            }

            .typing-dot {
                width: 4px;
                height: 4px;
                background: var(--text-muted);
                border-radius: 50%;
                animation: typingDot 1.4s infinite;
            }

            .typing-dot:nth-child(2) { animation-delay: 0.2s; }
            .typing-dot:nth-child(3) { animation-delay: 0.4s; }

            @keyframes typingDot {
                0%, 60%, 100% { opacity: 0.3; }
                30% { opacity: 1; }
            }

            .welcome-screen {
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                height: 100%;
                text-align: center;
                gap: 1rem;
                padding: 2rem;
            }

            .welcome-icon {
                width: 64px;
                height: 64px;
                background: var(--accent);
                border-radius: 50%;
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: 2rem;
                margin-bottom: 0.5rem;
            }

            .welcome-title {
                font-size: 1.5rem;
                font-weight: 600;
                margin-bottom: 0.5rem;
            }

            .welcome-subtitle {
                color: var(--text-secondary);
                font-size: 0.975rem;
                max-width: 400px;
            }

            @media (max-width: 768px) {
                .app {
                    border: none;
                }
                
                .header {
                    padding: 1rem;
                }
                
                .message {
                    max-width: 90%;
                }
                
                .input-container {
                    padding: 1rem;
                }
            }
        </style>
    </head>
    <body>
        <div class="app">
            <header class="header">
                <div class="header-left">
                    <div class="status-indicator" id="statusIndicator"></div>
                    <h1>Browser Agent</h1>
                </div>
                <div class="header-actions">
                    <button id="stopBtn" class="stop-btn" disabled>
                        <svg viewBox="0 0 24 24">
                            <rect x="6" y="6" width="12" height="12" rx="1"/>
                        </svg>
                        Stop
                    </button>
                </div>
            </header>

            <div class="chat-container" id="chatContainer">
                <div class="welcome-screen" id="welcomeScreen">
                    <div class="welcome-icon">🤖</div>
                    <h2 class="welcome-title">Browser Agent AI</h2>
                    <p class="welcome-subtitle">
                        Your intelligent browser automation assistant. I can navigate websites, 
                        interact with pages, and perform complex web tasks for you.
                    </p>
                </div>
            </div>

            <div class="typing-indicator" id="typingIndicator">
                <span style="color: var(--text-muted); font-size: 0.875rem;">Agent is thinking</span>
                <div class="typing-dots">
                    <div class="typing-dot"></div>
                    <div class="typing-dot"></div>
                    <div class="typing-dot"></div>
                </div>
            </div>

            <div class="input-container">
                <div class="input-wrapper">
                    <textarea 
                        id="messageInput" 
                        class="input-box" 
                        placeholder="Ask me to browse the web, find information, or automate tasks..." 
                        rows="1"
                        disabled
                    ></textarea>
                </div>
                <button id="sendBtn" class="send-btn" disabled>
                    <svg viewBox="0 0 24 24">
                        <path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z"/>
                    </svg>
                </button>
            </div>

            <div class="status-bar">
                <span id="statusText">Connecting...</span>
            </div>
        </div>

        <script>
            const sessionId = 'browser-agent-' + Math.random().toString(36).substr(2, 9);
            const ws = new WebSocket(`ws://localhost:8000/ws/${sessionId}`);
            
            const elements = {
                chatContainer: document.getElementById('chatContainer'),
                messageInput: document.getElementById('messageInput'),
                sendBtn: document.getElementById('sendBtn'),
                stopBtn: document.getElementById('stopBtn'),
                statusText: document.getElementById('statusText'),
                statusIndicator: document.getElementById('statusIndicator'),
                welcomeScreen: document.getElementById('welcomeScreen'),
                typingIndicator: document.getElementById('typingIndicator')
            };
            
            let isConnected = false;
            let messageCount = 0;

            function updateConnectionStatus(connected) {
                isConnected = connected;
                elements.statusIndicator.classList.toggle('connected', connected);
                elements.messageInput.disabled = !connected;
                elements.sendBtn.disabled = !connected;
                elements.stopBtn.disabled = !connected;
            }

            function showTyping() {
                elements.typingIndicator.classList.add('active');
                elements.chatContainer.scrollTop = elements.chatContainer.scrollHeight;
            }

            function hideTyping() {
                elements.typingIndicator.classList.remove('active');
            }

            function addMessage(type, content, skipDuplicate = true) {
                // Prevent duplicate messages
                if (skipDuplicate) {
                    const lastMessage = elements.chatContainer.lastElementChild;
                    if (lastMessage && lastMessage.textContent.includes(content)) {
                        return;
                    }
                }

                // Remove welcome screen on first message
                if (elements.welcomeScreen) {
                    elements.welcomeScreen.remove();
                }

                const messageDiv = document.createElement('div');
                messageDiv.className = `message ${type}`;
                messageDiv.dataset.messageId = ++messageCount;
                
                const avatar = document.createElement('div');
                avatar.className = 'message-avatar';
                avatar.textContent = type === 'user' ? 'U' : type === 'agent' ? 'A' : 'S';
                
                const messageContent = document.createElement('div');
                messageContent.className = 'message-content';
                messageContent.textContent = content;
                
                messageDiv.appendChild(avatar);
                messageDiv.appendChild(messageContent);
                elements.chatContainer.appendChild(messageDiv);
                
                // Smooth scroll to bottom
                setTimeout(() => {
                    elements.chatContainer.scrollTop = elements.chatContainer.scrollHeight;
                }, 50);
            }

            function autoResize(textarea) {
                textarea.style.height = 'auto';
                textarea.style.height = Math.min(textarea.scrollHeight, 120) + 'px';
            }

            ws.onopen = function() {
                console.log('WebSocket connected');
                updateConnectionStatus(true);
                elements.statusText.textContent = 'Connected - Ready to chat!';
                setTimeout(() => elements.messageInput.focus(), 100);
            };

            ws.onmessage = function(event) {
                const data = JSON.parse(event.data);
                console.log('Received:', data);
                
                hideTyping();
                
                switch(data.type) {
                    case 'agent_message':
                        addMessage('agent', data.content);
                        elements.statusText.textContent = 'Ready for your next request';
                        break;
                    case 'input_request':
                        elements.statusText.textContent = 'Type your message below';
                        elements.messageInput.focus();
                        break;
                    case 'system_message':
                        addMessage('system', data.content);
                        break;
                }
            };

            ws.onclose = function() {
                console.log('WebSocket disconnected');
                updateConnectionStatus(false);
                elements.statusText.textContent = 'Disconnected - Refresh to reconnect';
                addMessage('system', 'Connection lost. Please refresh the page to reconnect.');
            };

            ws.onerror = function(error) {
                console.error('WebSocket error:', error);
                elements.statusText.textContent = 'Connection error';
            };

            function sendMessage() {
                const message = elements.messageInput.value.trim();
                if (!message || !isConnected) return;

                addMessage('user', message, false);
                showTyping();
                elements.statusText.textContent = 'Agent is processing your request...';
                
                ws.send(JSON.stringify({
                    type: 'user_input',
                    content: message
                }));

                elements.messageInput.value = '';
                autoResize(elements.messageInput);
            }

            function stopAgent() {
                if (!isConnected) return;

                hideTyping();
                addMessage('system', 'Stopping current operation and disconnecting...', false);
                elements.statusText.textContent = 'Disconnecting...';
                
                // Send stop signal to agent
                ws.send(JSON.stringify({
                    type: 'stop_request'
                }));

                // Close connection after a short delay
                setTimeout(() => {
                    ws.close();
                }, 500);
            }

            // Event listeners
            elements.messageInput.addEventListener('input', function() {
                autoResize(this);
            });

            elements.messageInput.addEventListener('keydown', function(e) {
                if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    sendMessage();
                }
            });

            elements.sendBtn.addEventListener('click', sendMessage);
            elements.stopBtn.addEventListener('click', stopAgent);

            // Initial setup
            autoResize(elements.messageInput);
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)

@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    """WebSocket endpoint for real-time communication."""
    await manager.connect(websocket, session_id)
    
    try:
        while True:
            # Wait for messages from the client
            data = await websocket.receive_text()
            message = json.loads(data)
            
            logger.info(f"Received message from {session_id}: {message}")
            
            if message["type"] == "user_input":
                # Store the user input in the message queue for the agent to pick up
                if session_id in manager.message_queues:
                    print(f"WebServer: Putting message in queue for {session_id}: {message['content']}")
                    await manager.message_queues[session_id].put(message["content"])
                    print(f"WebServer: Queue size after put: {manager.message_queues[session_id].qsize()}")
                else:
                    print(f"WebServer: No queue found for session {session_id}")
            
            elif message["type"] == "stop_request":
                # Handle stop request - put a special stop message in the queue
                if session_id in manager.message_queues:
                    print(f"WebServer: Received stop request for {session_id}")
                    await manager.message_queues[session_id].put("__STOP_AGENT__")
                    # Also send confirmation back to client
                    await manager.send_message(session_id, {
                        "type": "system_message",
                        "content": "Stop request received. Disconnecting..."
                    })
                else:
                    print(f"WebServer: No queue found for stop request in session {session_id}")
                
    except WebSocketDisconnect:
        manager.disconnect(session_id)
        logger.info(f"WebSocket disconnected: {session_id}")

# Global variable to store the current session for the agent
current_session_id = None

def set_current_session(session_id: str):
    """Set the current session ID for the browser agent."""
    global current_session_id
    current_session_id = session_id

def get_current_session() -> Optional[str]:
    """Get the current session ID."""
    return current_session_id

async def send_agent_message(content: str):
    """Send a message from the agent to the current session."""
    if current_session_id:
        await manager.send_message(current_session_id, {
            "type": "agent_message",
            "content": content
        })

async def wait_for_user_input() -> str:
    """Wait for user input from the current session."""
    if current_session_id and current_session_id in manager.message_queues:
        return await manager.message_queues[current_session_id].get()
    return ""

def get_manager():
    """Get the connection manager instance."""
    return manager

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)