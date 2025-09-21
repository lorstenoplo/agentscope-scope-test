# Browser Agent with WebSocket UI

This is an enhanced version of the Browser Agent that provides a web-based chat interface instead of terminal input/output.

## Features

- 🌐 **Web-based Chat UI**: Clean, responsive chat interface accessible via browser
- 🔄 **Real-time Communication**: WebSocket-based bidirectional communication
- 📱 **Lightweight**: Built with FastAPI for minimal overhead
- 🤖 **Full Agent Capabilities**: All original browser automation features preserved
- 📊 **Streaming Output**: Agent responses stream in real-time to the UI

## Setup

1. **Install additional dependencies:**

   ```bash
   pip install -r requirements_websocket.txt
   ```

2. **Ensure you have your environment set up:**
   - Set `GEMINI_API_KEY` in your `.env` file
   - Make sure `npx @playwright/mcp@latest` is available

## Usage

1. **Start the application:**

   ```bash
   python main_websocket.py
   ```

2. **Open the web interface:**

   - Navigate to `http://localhost:8000` in your browser
   - The chat interface will load automatically

3. **Start chatting:**
   - Type your requests in the input box
   - Press Enter or click Send
   - Watch as the agent responds in real-time
   - Type "exit", "quit", or "bye" to end the session

## How It Works

### Architecture

```
Browser (http://localhost:8000)
    ↕ WebSocket
FastAPI Server (web_server.py)
    ↕ In-Memory Queues
Browser Agent (websocket_agent.py)
    ↕ MCP Protocol
Playwright Tools
```

### Key Components

1. **`web_server.py`**: FastAPI server with WebSocket endpoints and HTML UI
2. **`websocket_input.py`**: Custom UserInput class that receives input via WebSocket
3. **`websocket_agent.py`**: Enhanced agent that sends output via WebSocket
4. **`main_websocket.py`**: Main application that orchestrates everything

### Custom Input Flow

1. Agent requests user input
2. WebSocket message sent to browser: `{"type": "input_request"}`
3. User types in browser and presses Enter
4. Browser sends: `{"type": "user_input", "content": "user message"}`
5. Input delivered to agent via asyncio Queue
6. Agent processes and responds via WebSocket

### Custom Output Flow

1. Agent calls `print()` method
2. `WebSocketBrowserAgent.print()` extracts text content
3. Message sent via WebSocket: `{"type": "agent_message", "content": "response"}`
4. Browser displays message in chat interface

## Customization

### Changing the UI

Edit the HTML content in `web_server.py` at the `get_ui()` function to customize:

- Styling (CSS)
- Layout
- JavaScript behavior

### Adding Features

- **File Upload**: Extend WebSocket protocol to handle file uploads
- **Voice Input**: Add speech recognition in the browser
- **Structured Input**: Enhance to handle pydantic model forms
- **Multiple Sessions**: Support concurrent users

### Server Configuration

Modify `main_websocket.py` to change:

- Port (default: 8000)
- Host (default: 0.0.0.0)
- CORS settings
- Authentication

## Example Usage

**User**: "Navigate to reddit.com and search for Python tutorials"

**Agent**: "I'll help you navigate to Reddit and search for Python tutorials. Let me break this down:

1. First, I'll navigate to reddit.com
2. Then I'll look for the search functionality
3. Finally, I'll search for Python tutorials

Let me start..."

_[Agent proceeds to automate the browser tasks while providing real-time updates]_

## Troubleshooting

### WebSocket Connection Issues

- Ensure port 8000 is not blocked by firewall
- Check browser console for WebSocket errors
- Verify FastAPI server is running

### Agent Not Responding

- Check terminal for error messages
- Verify GEMINI_API_KEY is set correctly
- Ensure MCP server is properly installed

### Browser Tools Not Working

- Run `npx @playwright/mcp@latest` manually to test
- Check if all dependencies are installed
- Verify network connectivity

## Development

To extend this implementation:

1. **Fork the code** and create your own version
2. **Add new message types** in the WebSocket protocol
3. **Enhance the UI** with additional features
4. **Add authentication** for multi-user support
5. **Implement persistence** for chat history

The modular design makes it easy to swap components or add new features without breaking existing functionality.
