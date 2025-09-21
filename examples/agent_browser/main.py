# -*- coding: utf-8 -*-
"""The main entry point of the browser agent example."""
import asyncio
import os
import copy
from dotenv import load_dotenv

from agentscope.formatter import GeminiChatFormatter
from agentscope.memory import InMemoryMemory
from agentscope.model import GeminiChatModel
from agentscope.tool import Toolkit
from agentscope.mcp import StdIOStatefulClient
from agentscope.agent import UserAgent
from agentscope.message import Msg, ToolUseBlock, ToolResultBlock

from browser_agent import BrowserAgent  # pylint: disable=C0411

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
    
    # Debug: Print the cleaned schema to see what we're sending (comment out for production)
    # print(f"Cleaned schema for tool: {cleaned_schema.get('name', 'unknown')}")
    # print(json.dumps(cleaned_schema, indent=2)[:500] + "..." if len(json.dumps(cleaned_schema)) > 500 else json.dumps(cleaned_schema, indent=2))
    
    return cleaned_schema


class GeminiCompatibleBrowserAgent(BrowserAgent):
    """Browser Agent with Gemini-compatible tool schema handling."""
    
    async def _reasoning(self):
        """Override the reasoning method to clean tool schemas for Gemini compatibility."""
        # Properly await the formatter
        prompt = await self.formatter.format(
            msgs=[
                Msg("system", self.sys_prompt, "system"),
                *await self.memory.get_memory(),
            ],
        )

        # Get the original schemas and clean them for Gemini
        original_schemas = self.toolkit.get_json_schemas()
        cleaned_schemas = []
        for schema in original_schemas:
            cleaned_schema = clean_schema_for_gemini(schema)
            cleaned_schemas.append(cleaned_schema)

        res = await self.model(
            prompt,
            tools=cleaned_schemas,
        )

        # Handle output from the model
        interrupted_by_user = False
        msg = None
        try:
            if self.model.stream:
                msg = Msg(self.name, [], "assistant")
                async for content_chunk in res:  # type: ignore
                    if (content_chunk and 
                        hasattr(content_chunk, 'content') and 
                        content_chunk.content is not None):
                        msg.content = content_chunk.content
                    await self.print(msg, False)
                await self.print(msg, True)
            else:
                # For non-streaming, res should be a ChatResponse
                try:
                    content = getattr(res, 'content', None)
                    if content is not None:
                        msg = Msg(self.name, list(content), "assistant")
                    else:
                        msg = Msg(self.name, "No response content", "assistant")
                except Exception:
                    msg = Msg(self.name, str(res), "assistant")
                await self.print(msg, True)

            return msg

        except asyncio.CancelledError as e:
            interrupted_by_user = True
            raise e from None

        finally:
            if msg and not msg.has_content_blocks("tool_use"):
                # Turn plain text response into a tool call of the finish function
                import shortuuid
                msg.content = [
                    ToolUseBlock(
                        id=shortuuid.uuid(),
                        type="tool_use",
                        name=self.finish_function_name,
                        input={"response": msg.get_text_content()},
                    ),
                ]

            # Add message to memory if it exists
            if msg:
                await self.memory.add(msg)

            # Post-process for user interruption
            if interrupted_by_user and msg:
                tool_use_blocks = msg.get_content_blocks("tool_use")
                for tool_call in tool_use_blocks:
                    msg_res = Msg(
                        "system",
                        [
                            ToolResultBlock(
                                type="tool_result",
                                id=tool_call["id"],
                                name=tool_call["name"],
                                output="The tool call has been interrupted by the user.",
                            ),
                        ],
                        "system",
                    )
                    await self.memory.add(msg_res)
                    await self.print(msg_res, True)


async def main() -> None:
    """The main entry point for the browser agent example."""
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

        # Create browser agent with Gemini compatibility
        gemini_api_key = os.environ.get("GEMINI_API_KEY")
        if not gemini_api_key:
            raise ValueError("GEMINI_API_KEY environment variable is required")
            
        agent = GeminiCompatibleBrowserAgent(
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
        user = UserAgent("Bob")

        msg = None
        while True:
            msg = await user(msg)
            if msg.get_text_content() == "exit":
                break
            msg = await agent(msg)

    except Exception as e:
        print(f"An error occurred: {e}")
        print("Cleaning up browser client...")
    finally:
        # Ensure browser client is always closed,
        # regardless of success or failure
        try:
            await browser_client.close()
            print("Browser client closed successfully.")
        except Exception as cleanup_error:
            print(f"Error while closing browser client: {cleanup_error}")


if __name__ == "__main__":
    print("Starting Browser Agent Example with Gemini...")
    print(
        "The browser agent will use "
        "playwright-mcp (https://github.com/microsoft/playwright-mcp) "
        "with Google Gemini as the LLM. "
        "Make sure the MCP server can be installed "
        "by `npx @playwright/mcp@latest` and you have set your GEMINI_API_KEY in the .env file",
    )

    asyncio.run(main())
