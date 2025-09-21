# -*- coding: utf-8 -*-
"""Browser Agent"""
# pylint: disable=W0212

import os
import re
import uuid
from typing import Optional, Any

from agentscope.agent import ReActAgent
from agentscope.formatter import FormatterBase
from agentscope.memory import MemoryBase
from agentscope.message import (
    Msg,
    ToolUseBlock,
    TextBlock,
)
from agentscope.model import ChatModelBase
from agentscope.tool import Toolkit
from agentscope.token import TokenCounterBase, GeminiTokenCounter

from dotenv import load_dotenv

load_dotenv()

_BROWSER_AGENT_DEFAULT_SYS_PROMPT = (
    "You are a helpful browser automation assistant. "
    "You can navigate websites, take screenshots, and interact with web pages."
    "Always describe what you see and plan your next steps clearly. "
    "When taking actions, explain what you're doing and why."
)
_BROWSER_AGENT_REASONING_PROMPT = (
    "You are browsing the current website. "
    "The snapshot (and screenshot) of the current webpage is (are) given "
    "below. Since you can only view the latest webpage, "
    "you must promptly summarize current status, record required data, "
    "and plan your next steps."
)


async def browser_agent_default_url_pre_reply(
    self: "BrowserAgent",  # pylint: disable=W0613
    *args: Any,  # pylint: disable=W0613
    **kwargs: Any,  # pylint: disable=W0613
) -> None:
    """Navigate to start URL if this is the first interaction"""
    if self.start_url and not self._has_initial_navigated:
        await self._navigate_to_start_url()
        self._has_initial_navigated = True


async def browser_agent_summarize_mem_pre_reasoning(
    self: "BrowserAgent",  # pylint: disable=W0613
    *args: Any,
    **kwargs: Any,
) -> None:
    """Summarize memory if too long"""
    mem_len = await self.memory.size()
    if mem_len > self.max_memory_length:
        await self._memory_summarizing()


async def browser_agent_observe_pre_reasoning(
    self: "BrowserAgent",  # pylint: disable=W0613
    *args: Any,
    **kwargs: Any,
) -> None:
    """Get a snapshot in text before reasoning"""
    snapshot_msg = await self._get_snapshot_in_text()
    await self.memory.add(snapshot_msg)


async def browser_agent_remove_observation_post_reasoning(
    self: "BrowserAgent",  # pylint: disable=W0613
    *args: Any,
    **kwargs: Any,
) -> None:
    """Remove the snapshot msg after reasoning"""
    mem_len = await self.memory.size()
    if mem_len >= 2:
        await self.memory.delete(mem_len - 2)


async def browser_agent_post_acting_clean_content(
    self: "BrowserAgent",  # pylint: disable=W0613
    *args: Any,
    **kwargs: Any,
) -> None:
    """
    Hook func for cleaning the messy return after action.
    Observation will be done before reasoning steps.
    """
    mem_msgs = await self.memory.get_memory()
    mem_length = await self.memory.size()
    if len(mem_msgs) == 0:
        return
    last_output_msg = mem_msgs[-1]
    
    # Process content blocks correctly using get_content_blocks
    tool_result_blocks = last_output_msg.get_content_blocks("tool_result")
    if not tool_result_blocks:
        return
    
    # Create modified blocks by processing the output content
    modified_blocks = []
    for block in tool_result_blocks:
        if isinstance(block, dict) and block.get("type") == "tool_result":
            output = block.get("output")
            if isinstance(output, list):
                # Process list of content blocks
                modified_output = []
                for item in output:
                    if isinstance(item, dict) and item.get("type") == "text":
                        # Clean the text content
                        if "text" in item:
                            modified_item = {
                                "type": "text",
                                "text": self._filter_execution_text(item["text"])
                            }
                            modified_output.append(modified_item)
                        else:
                            modified_output.append(item)
                    else:
                        modified_output.append(item)
                # Create new block with modified output
                new_block = {
                    "type": "tool_result",
                    "id": block.get("id", ""),
                    "name": block.get("name", ""),
                    "output": modified_output
                }
                modified_blocks.append(new_block)
            elif isinstance(output, str):
                # Process string output directly
                new_block = {
                    "type": "tool_result",
                    "id": block.get("id", ""),
                    "name": block.get("name", ""),
                    "output": self._filter_execution_text(output)
                }
                modified_blocks.append(new_block)
            else:
                modified_blocks.append(block)
        else:
            modified_blocks.append(block)
    
    # If we modified any blocks, update the message content
    if modified_blocks:
        # Get all content blocks and replace tool_result blocks
        all_blocks = last_output_msg.get_content_blocks()
        new_content = []
        
        for block in all_blocks:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                # Replace with modified version if available
                found_replacement = False
                for mod_block in modified_blocks:
                    if (mod_block.get("id") == block.get("id") and 
                        mod_block.get("name") == block.get("name")):
                        new_content.append(mod_block)
                        found_replacement = True
                        break
                if not found_replacement:
                    new_content.append(block)
            else:
                new_content.append(block)
        
        # Create new message with modified content
        new_msg = Msg(
            name=last_output_msg.name,
            content=new_content,
            role="assistant",  # Use explicit role type
        )
        
        await self.memory.delete(mem_length - 1)
        await self.memory.add(new_msg)


class BrowserAgent(ReActAgent):
    """
    Browser Agent that extends ReActAgent with browser-specific capabilities.

    The agent leverages MCP (Model Context Protocol) servers to access browser
    tools with Playwright, enabling sophisticated web automation tasks.

    Example:
        .. code-block:: python

            agent = BrowserAgent(
                name="web_navigator",
                model=my_chat_model,
                formatter=my_formatter,
                memory=my_memory,
                toolkit=browser_toolkit,
                start_url="https://example.com"
            )

            response = await agent.reply("Search for Python tutorials")
    """

    def __init__(
        self,
        name: str,
        model: ChatModelBase,
        formatter: FormatterBase,
        memory: MemoryBase,
        toolkit: Toolkit,
        sys_prompt: str = _BROWSER_AGENT_DEFAULT_SYS_PROMPT,
        max_iters: int = 50,
        start_url: Optional[str] = "https://www.google.com",
        reasoning_prompt: str = _BROWSER_AGENT_REASONING_PROMPT,
        token_counter: TokenCounterBase = GeminiTokenCounter(api_key=os.environ.get("GEMINI_API_KEY", ""), model_name="gemini-2.5-flash-lite"),
        max_mem_length: int = 30,
    ) -> None:
        """Initialize the Browser Agent.

        Args:
            name (str):
                The unique identifier name for the agent instance.
            model (ChatModelBase):
                The chat model used for generating responses and reasoning.
            formatter (FormatterBase):
                The formatter used to convert messages into the required format
                 for the model API.
            memory (MemoryBase):
                The memory component used to store and retrieve dialogue
                history.
            toolkit (Toolkit):
                A toolkit object containing the browser tool functions and
                utilities.
            sys_prompt (str, optional):
                The system prompt that defines the agent's behavior and
                personality.
                Defaults to _BROWSER_AGENT_DEFAULT_SYS_PROMPT.
            max_iters (int, optional):
                The maximum number of reasoning-acting loop iterations.
                Defaults to 50.
            start_url (Optional[str], optional):
                The initial URL to navigate to when the agent starts.
                Defaults to "https://www.google.com".
            reasoning_prompt (str, optional):
                The prompt used during the reasoning phase to guide
                decision-making.
                Defaults to _BROWSER_AGENT_REASONING_PROMPT.

        Returns:
            None
        """
        super().__init__(
            name=name,
            sys_prompt=sys_prompt,
            model=model,
            formatter=formatter,
            memory=memory,
            toolkit=toolkit,
            max_iters=max_iters,
        )

        self.start_url = start_url
        self._has_initial_navigated = False
        self.reasoning_prompt = reasoning_prompt
        self.max_memory_length = max_mem_length
        self.token_estimator = token_counter

        self.register_instance_hook(
            "pre_reply",
            "browser_agent_default_url_pre_reply",
            browser_agent_default_url_pre_reply,
        )

        self.register_instance_hook(
            "pre_reasoning",
            "browser_agent_summarize_mem_pre_reasoning",
            browser_agent_summarize_mem_pre_reasoning,
        )

        self.register_instance_hook(
            "pre_reasoning",
            "browser_agent_observe_pre_reasoning",
            browser_agent_observe_pre_reasoning,
        )

        self.register_instance_hook(
            "post_reasoning",
            "browser_agent_remove_observation_post_reasoning",
            browser_agent_remove_observation_post_reasoning,
        )

        self.register_instance_hook(
            "post_acting",
            "browser_agent_post_acting_clean_content",
            browser_agent_post_acting_clean_content,
        )

    async def _navigate_to_start_url(self) -> None:
        """
        Navigate to the specified start URL using the browser_navigate tool.

        This method is automatically called during the first interaction to
        navigate to the configured start URL. It executes the browser
        navigation tool and processes the response to ensure the
        initial page is loaded.

        Returns:
            None
        """
        tool_call = ToolUseBlock(
            id=str(uuid.uuid4()),
            type="tool_use",
            name="browser_navigate",
            input={"url": self.start_url},
        )

        # Execute the navigation tool
        await self.toolkit.call_tool_function(tool_call)

    async def _get_snapshot_in_text(self) -> Msg:
        """Capture a text-based snapshot of the current webpage content.

        This method uses the browser_snapshot tool to retrieve the current
        webpage content in text format, which is used during the reasoning
        phase to provide context about the current browser state.

        Returns:
            str: A text representation of the current webpage content,
                including elements, structure, and visible text.

        Note:
            This method is called automatically during the reasoning phase and
            provides essential context for decision-making about next actions.
        """
        snapshot_tool_call = ToolUseBlock(
            type="tool_use",
            id=str(uuid.uuid4()),  # Generate a unique ID for the tool call
            name="browser_snapshot",
            input={},  # No parameters required for this tool
        )
        snapshot_response = await self.toolkit.call_tool_function(
            snapshot_tool_call,
        )
        snapshot_str = ""
        async for chunk in snapshot_response:
            # ToolResponse has a content field with list of content blocks
            if chunk and hasattr(chunk, 'content') and chunk.content is not None:
                for content_block in chunk.content:
                    if isinstance(content_block, dict) and content_block.get("type") == "text":
                        if "text" in content_block:
                            snapshot_str += content_block["text"]

        msg_observe = Msg(
            "user",
            content=[
                TextBlock(
                    type="text",
                    text=self.reasoning_prompt + "\n" + snapshot_str,
                ),
            ],
            role="user",
        )

        return msg_observe

    async def _memory_summarizing(self) -> None:
        """Summarize the current memory content to prevent context overflow.

        This method is called periodically to condense the conversation history
        by generating a summary of progress and maintaining only essential
        information. It preserves the initial user question and creates a
        concise summary of what has been accomplished and what remains to be
        done.

        Returns:
            None

        Note:
            This method is automatically called every 10 iterations to manage
            memory usage and maintain context relevance. The summarization
            helps prevent token limit issues while preserving important task
            context.
        """
        # Extract the initial user question
        initial_question = None
        memory_msgs = await self.memory.get_memory()
        for msg in memory_msgs:
            if msg.role == "user":
                initial_question = msg.content
                break

        # Generate a summary of the current progress
        hint_msg = Msg(
            "user",
            (
                "Summarize the current progress and outline the next steps "
                "for this task. Your summary should include:\n"
                "1. What has been completed so far.\n"
                "2. What key information has been found.\n"
                "3. What remains to be done.\n"
                "Ensure that your summary is clear, concise, and t"
                "hat no tasks are repeated or skipped."
            ),
            role="user",
        )

        # Format the prompt for the model
        prompt = await self.formatter.format(
            msgs=[
                Msg("system", self.sys_prompt, "system"),
                *memory_msgs,
                hint_msg,
            ],
        )

        # Call the model to generate the summary
        res = await self.model(prompt)

        # Handle response - the result type depends on whether streaming is enabled
        summary_text = ""
        
        try:
            # For streaming models, res is an AsyncGenerator
            # For non-streaming models, res is a ChatResponse
            if hasattr(res, '__aiter__'):
                # Streaming response - iterate over chunks
                async for content_chunk in res:  # type: ignore
                    if (content_chunk and 
                        hasattr(content_chunk, 'content') and 
                        content_chunk.content is not None):
                        for block in content_chunk.content:
                            if isinstance(block, dict) and block.get("type") == "text":
                                summary_text += block.get("text", "")
            else:
                # Non-streaming response - single ChatResponse object
                content = getattr(res, 'content', None)
                if content is not None:
                    for block in content:  # type: ignore
                        if isinstance(block, dict) and block.get("type") == "text":
                            summary_text += block.get("text", "")
        except Exception as e:
            print(f"Error processing model response: {e}")
            summary_text = "Error generating summary"

        # Update the memory with the summarized content
        summarized_memory = []
        if initial_question:
            summarized_memory.append(
                Msg("user", initial_question, role="user"),
            )
        summarized_memory.append(
            Msg(self.name, summary_text, role="assistant"),
        )

        # Clear and reload memory
        await self.memory.clear()
        for msg in summarized_memory:
            await self.memory.add(msg)

    @staticmethod
    def _filter_execution_text(
        text: str,
        keep_page_state: bool = False,
    ) -> str:
        """
        Filter and clean browser tool execution output to remove verbose
        content.

        This utility method removes unnecessary verbose content from browser
        tool responses, including JavaScript code blocks, console messages,
        and YAML content that can overwhelm the context window without
        providing useful information.

        Args:
            text (str):
                The raw execution text from browser tools that
                needs to be filtered.
            keep_page_state (bool, optional):
                Whether to preserve page state information
                including URL and YAML content. Defaults to False.

        Returns:
            str: The filtered execution text.
        """
        if not keep_page_state:
            # Remove Page Snapshot and YAML content
            text = re.sub(r"- Page URL.*", "", text, flags=re.DOTALL)
            text = re.sub(r"```yaml.*?```", "", text, flags=re.DOTALL)
        # Remove JavaScript code blocks
        text = re.sub(r"```js.*?```", "", text, flags=re.DOTALL)
        # Remove console messages section that can be very verbose
        # (between "### New console messages" and "### Page state")
        text = re.sub(
            r"### New console messages.*?(?=### Page state)",
            "",
            text,
            flags=re.DOTALL,
        )
        # Trim leading/trailing whitespace
        return text.strip()
