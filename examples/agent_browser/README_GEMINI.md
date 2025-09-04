# Browser Agent with Gemini

This example demonstrates how to use AgentScope's Browser Agent with Google Gemini as the language model.

## Prerequisites

1. **Node.js**: Required for the playwright-mcp server
2. **Google Gemini API Key**: Get your API key from [Google AI Studio](https://makersuite.google.com/app/apikey)

## Setup

1. **Install Node.js dependencies**:

   ```bash
   npx @playwright/mcp@latest
   ```

2. **Set up your environment variables**:
   Edit the `.env` file in this directory and replace `your_gemini_api_key_here` with your actual Gemini API key:

   ```
   GEMINI_API_KEY=your_actual_api_key_here
   ```

3. **Install Python dependencies** (if not already installed):
   ```bash
   pip install python-dotenv
   ```

## Running the Example

1. Make sure you're in the agent_browser directory:

   ```bash
   cd examples/agent_browser
   ```

2. Run the example:

   ```bash
   python main.py
   ```

3. The browser agent will start and you can interact with it through the command line. Type "exit" to quit.

## Features

- **Web Browsing**: The agent can navigate websites, take screenshots, and interact with web elements
- **Google Gemini Integration**: Uses Google's Gemini model for natural language understanding and generation
- **Playwright MCP**: Leverages Microsoft's Playwright MCP server for browser automation

## Usage Examples

Once the agent is running, you can give it commands like:

- "Go to Wikipedia and search for Python programming"
- "Take a screenshot of the current page"
- "Click on the first search result"
- "Navigate to example.com"

The agent will automatically handle browser interactions and provide feedback on what it's doing.
