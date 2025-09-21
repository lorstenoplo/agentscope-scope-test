# -*- coding: utf-8 -*-
"""WebSocket User Input for Browser Agent UI"""
import asyncio
from typing import Any, Type, Optional
from pydantic import BaseModel
from agentscope.agent._user_input import UserInputBase, UserInputData
import web_server


class WebSocketUserInput(UserInputBase):
    """WebSocket-based user input for web UI integration."""
    
    def __init__(self, session_id: str):
        """Initialize with session ID."""
        self.session_id = session_id
        self._waiting_for_input = False
    
    async def __call__(
        self,
        agent_id: str,
        agent_name: str,
        *args: Any,
        structured_model: Type[BaseModel] | None = None,
        **kwargs: Any,
    ) -> UserInputData:
        """Handle user input from WebSocket.
        
        Args:
            agent_id (str): The agent identifier.
            agent_name (str): The agent name.
            structured_model (Type[BaseModel] | None): A base model class for structured input.
            
        Returns:
            UserInputData: The user input data.
        """
        # Send a message to the frontend requesting input
        manager = web_server.get_manager()
        await manager.send_message(self.session_id, {
            "type": "input_request",
            "agent_id": agent_id,
            "agent_name": agent_name,
            "message": f"Waiting for input from {agent_name}..."
        })
        
        self._waiting_for_input = True
        print(f"WebSocketUserInput: Waiting for input from session {self.session_id}")
        
        # Wait for user input from the WebSocket
        try:
            manager = web_server.get_manager()
            if self.session_id in manager.message_queues:
                queue = manager.message_queues[self.session_id]
                
                # Check if there's already a message in the queue first
                print(f"WebSocketUserInput: Queue size before get: {queue.qsize()}")
                
                user_input = ""
                if queue.qsize() > 0:
                    # Get existing message immediately
                    user_input = await queue.get()
                    print(f"WebSocketUserInput: Got existing message from queue: {user_input}")
                else:
                    # Use polling with short intervals to check for messages
                    print(f"WebSocketUserInput: No existing messages, polling for new input...")
                    
                    max_wait_time = 300.0  # 5 minutes total
                    poll_interval = 0.1   # Check every 100ms
                    elapsed_time = 0.0
                    
                    while elapsed_time < max_wait_time and self._waiting_for_input:
                        if queue.qsize() > 0:
                            user_input = await queue.get()
                            print(f"WebSocketUserInput: Got message from polling: {user_input}")
                            
                            # Check for stop signal
                            if user_input == "__STOP_AGENT__":
                                print(f"WebSocketUserInput: Received stop signal")
                                user_input = "exit"  # Convert to exit command
                            break
                        
                        # Wait a short interval before checking again
                        await asyncio.sleep(poll_interval)
                        elapsed_time += poll_interval
                    
                    if user_input == "":
                        print(f"WebSocketUserInput: Timeout after {elapsed_time:.1f}s, no input received")
                        user_input = ""
            else:
                print(f"WebSocketUserInput: No message queue found for {self.session_id}")
                user_input = ""
            
            self._waiting_for_input = False
            
            # Handle structured input if required
            structured_input = None
            if structured_model is not None:
                # For now, we'll skip structured input handling
                # This can be enhanced later with a proper form UI
                structured_input = {}
            
            # Create blocks input - create a TextBlock
            from agentscope.message import TextBlock
            from typing import List, Union
            blocks_input: List[Union[TextBlock, Any]] = [TextBlock(type="text", text=user_input)]
            
            return UserInputData(
                blocks_input=blocks_input,
                structured_input=structured_input,
            )
            
        except Exception as e:
            self._waiting_for_input = False
            # Return empty input on error
            from agentscope.message import TextBlock
            from typing import List, Union
            empty_blocks: List[Union[TextBlock, Any]] = [TextBlock(type="text", text="")]
            return UserInputData(
                blocks_input=empty_blocks,
                structured_input=None,
            )
    
    @property
    def is_waiting_for_input(self) -> bool:
        """Check if currently waiting for user input."""
        return self._waiting_for_input