# -*- coding: utf-8 -*-
"""WebSocket-enabled Browser Agent"""
import asyncio
from typing import Any, Optional
from agentscope.message import Msg
from browser_agent import BrowserAgent
import web_server


class WebSocketBrowserAgent(BrowserAgent):
    """Browser Agent that sends output via WebSocket instead of terminal."""
    
    def __init__(self, *args, **kwargs):
        """Initialize WebSocket Browser Agent."""
        super().__init__(*args, **kwargs)
        self._session_id: Optional[str] = None
    
    def set_session_id(self, session_id: str):
        """Set the WebSocket session ID for this agent."""
        self._session_id = session_id
        web_server.set_current_session(session_id)
    
    async def print(self, msg: Msg, last: bool = False) -> None:
        """Override print method to send output via WebSocket instead of terminal.
        
        Args:
            msg (Msg): The message to print.
            last (bool): Whether this is the last message in a stream.
        """
        if not self._session_id:
            # Fallback to terminal if no session ID is set
            return await super().print(msg, last)
        
        try:
            # Extract text content from the message
            content = ""
            if hasattr(msg, 'get_text_content'):
                content = msg.get_text_content()
            elif isinstance(msg.content, str):
                content = msg.content
            elif isinstance(msg.content, list):
                # Handle list of content blocks
                text_parts = []
                for block in msg.content:
                    if isinstance(block, dict):
                        if block.get("type") == "text" and "text" in block:
                            text_parts.append(block["text"])
                        elif "text" in block:
                            text_parts.append(str(block["text"]))
                    elif hasattr(block, 'text'):
                        text_parts.append(block.text)
                    else:
                        text_parts.append(str(block))
                content = " ".join(text_parts)
            else:
                content = str(msg.content)
            
            # Only send non-empty content
            if content and content.strip():
                await web_server.send_agent_message(content)
            
        except Exception as e:
            # Fallback to terminal on error
            print(f"Error sending message via WebSocket: {e}")
            await super().print(msg, last)


class WebSocketCompatibleBrowserAgent(WebSocketBrowserAgent):
    """WebSocket Browser Agent with Gemini-compatible tool schema handling."""
    
    async def _reasoning(self):
        """Override the reasoning method to clean tool schemas for Gemini compatibility."""
        # Import here to avoid circular imports
        from main_websocket import clean_schema_for_gemini
        
        # Store original toolkit method
        original_get_schemas = self.toolkit.get_json_schemas
        
        try:
            # Override toolkit's schema method temporarily
            def get_cleaned_schemas():
                original_schemas = original_get_schemas()
                cleaned_schemas = []
                for schema in original_schemas:
                    cleaned_schema = clean_schema_for_gemini(schema)
                    cleaned_schemas.append(cleaned_schema)
                return cleaned_schemas
            
            self.toolkit.get_json_schemas = get_cleaned_schemas
            
            # Call the parent's _reasoning method which handles all the complex logic
            result = await super()._reasoning()
            
            return result
        
        except Exception as e:
            print(f"Error in _reasoning method: {e}")
            error_msg = Msg(self.name, f"I encountered an error: {str(e)}", "assistant")
            await self.print(error_msg, True)
            return error_msg
        
        finally:
            # Always restore original method
            try:
                self.toolkit.get_json_schemas = original_get_schemas
            except:
                pass