# -*- coding: utf-8 -*-
"""The main entry point of the browser agent example with WebSocket UI."""
import asyncio
import os
import copy
import threading
from dotenv import load_dotenv

from agentscope.formatter import GeminiChatFormatter
from agentscope.memory import InMemoryMemory
from agentscope.model import GeminiChatModel
from agentscope.tool import Toolkit
from agentscope.mcp import StdIOStatefulClient
from agentscope.agent import UserAgent
from agentscope.message import Msg, ToolUseBlock, ToolResultBlock

from websocket_agent import WebSocketCompatibleBrowserAgent
from websocket_input import WebSocketUserInput
import web_server

# Load environment variables from .env file
load_dotenv()

# Initialize Laminar tracking if API key is available
try:
    from lmnr import Laminar, Instruments
    lmnr_api_key = os.getenv("LMNR_PROJECT_API_KEY")
    if lmnr_api_key:
        Laminar.initialize(project_api_key=lmnr_api_key, disable_batch=True)
        print("Laminar tracking initialized")
    else:
        print("LMNR_PROJECT_API_KEY not found, skipping Laminar initialization")
except ImportError:
    print("Laminar not installed, skipping tracking initialization")
except Exception as e:
    print(f"Error initializing Laminar: {e}")


def clean_schema_for_gemini(schema):
    """
    Clean schema to make it compatible with Gemini API.
    Removes unsupported properties like 'additional_properties'.
    """
    import json
    
    cleaned = copy.deepcopy(schema)
    
    def clean_recursive(obj):
        if isinstance(obj, dict):
            # Remove problematic keys that Gemini doesn't support
            problematic_keys = [
                'additional_properties', 
                'additionalProperties', 
                'patternProperties',
                'unevaluatedProperties',
                '$ref',
                '$id',
                '$schema',
                'examples',
                'default'  # Sometimes causes issues with complex defaults
            ]
            for key in problematic_keys:
                obj.pop(key, None)
            
            # Handle specific object patterns that cause issues
            if 'items' in obj and isinstance(obj['items'], dict):
                obj['items'] = clean_recursive(obj['items'])
            
            if 'properties' in obj and isinstance(obj['properties'], dict):
                cleaned_properties = {}
                for prop_key, prop_value in obj['properties'].items():
                    cleaned_properties[prop_key] = clean_recursive(prop_value)
                obj['properties'] = cleaned_properties
            
            # Recursively clean all other nested objects
            for key, value in list(obj.items()):
                if isinstance(value, (dict, list)):
                    obj[key] = clean_recursive(value)
        elif isinstance(obj, list):
            # Clean all items in list
            return [clean_recursive(item) for item in obj]
        
        return obj
    
    cleaned_schema = clean_recursive(cleaned)
    
    return cleaned_schema


def start_web_server():
    """Start the FastAPI web server in a separate thread."""
    import uvicorn
    uvicorn.run(web_server.app, host="0.0.0.0", port=8000, log_level="info")


async def run_agent_conversation():
    """Run the agent conversation loop with WebSocket integration."""
    # Wait a bit for the web server to start
    await asyncio.sleep(2)
    
    # Setup toolkit with browser tools from MCP server
    toolkit = Toolkit()
    browser_client = StdIOStatefulClient(
        name="playwright-mcp",
        command="npx",
        args=["@playwright/mcp@latest"],
    )

    try:
        # Connect to the browser client
        await browser_client.connect()
        await toolkit.register_mcp_client(browser_client)

        # Create browser agent with WebSocket compatibility
        gemini_api_key = os.environ.get("GEMINI_API_KEY")
        if not gemini_api_key:
            raise ValueError("GEMINI_API_KEY environment variable is required")
            
        agent = WebSocketCompatibleBrowserAgent(
            name="BrowserBot",
            model=GeminiChatModel(
                api_key=gemini_api_key,
                model_name="gemini-2.5-flash-lite",
                stream=True,
            ),
            formatter=GeminiChatFormatter(),
            memory=InMemoryMemory(),
            toolkit=toolkit,
            max_iters=50,
            start_url="https://www.google.com",
        )
        
        # Wait for a WebSocket connection
        print("Waiting for WebSocket connection from UI...")
        print("Please open http://localhost:8000 in your browser to start chatting!")
        
        # Keep checking for connections
        while True:
            manager = web_server.get_manager()
            if manager.active_connections:
                # Get the first connected session
                session_id = list(manager.active_connections.keys())[0]
                print(f"Connected to session: {session_id}")
                
                # Set up the agent with the session
                agent.set_session_id(session_id)
                
                # Create WebSocket user input
                websocket_user_input = WebSocketUserInput(session_id)
                
                # Create UserAgent with custom input method
                user = UserAgent("User")
                user.override_instance_input_method(websocket_user_input)
                
                # Send welcome message
                await web_server.send_agent_message("🤖 Browser Agent connected! I can help you automate web browsing tasks. What would you like me to do?")
                
                # Wait a moment to ensure WebSocket is fully ready
                await asyncio.sleep(0.5)
                
                # Start the conversation loop
                msg = None
                print(f"Main: Starting conversation loop for session {session_id}")
                while session_id in manager.active_connections:
                    try:
                        print(f"Main: Waiting for user input...")
                        msg = await user(msg)
                        print(f"Main: Received user message: {msg.get_text_content()}")
                        
                        # Check for exit command
                        text_content = msg.get_text_content()
                        if text_content and text_content.lower().strip() in ["exit", "quit", "bye"]:
                            await web_server.send_agent_message("👋 Goodbye! Thanks for using Browser Agent. You can close the browser tab now.")
                            break
                        
                        print(f"Main: Sending message to agent...")
                        msg = await agent(msg)
                        print(f"Main: Agent processing completed")
                        
                    except Exception as e:
                        print(f"Error in conversation loop: {e}")
                        await web_server.send_agent_message(f"❌ An error occurred: {str(e)}")
                        break
                
                print(f"Session {session_id} ended")
                
            await asyncio.sleep(1)

    except Exception as e:
        print(f"An error occurred: {e}")
        print("Cleaning up browser client...")
    finally:
        # Ensure browser client is always closed
        try:
            await browser_client.close()
            print("Browser client closed successfully.")
        except Exception as cleanup_error:
            print(f"Error while closing browser client: {cleanup_error}")


async def main():
    """Main entry point that starts both web server and agent."""
    # Start web server in a separate thread
    server_thread = threading.Thread(target=start_web_server, daemon=True)
    server_thread.start()
    
    print("Web server starting...")
    
    # Run the agent conversation
    await run_agent_conversation()


if __name__ == "__main__":
    print("🚀 Starting Browser Agent with Web UI...")
    print(
        "The browser agent will use "
        "playwright-mcp (https://github.com/microsoft/playwright-mcp) "
        "with Google Gemini as the LLM. "
        "Make sure the MCP server can be installed "
        "by `npx @playwright/mcp@latest` and you have set your GEMINI_API_KEY in the .env file"
    )
    print("\n📱 Web UI will be available at: http://localhost:8000")
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Shutting down...")
    except Exception as e:
        print(f"💥 Fatal error: {e}")