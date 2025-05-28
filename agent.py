import asyncio
import os
import sys
import json
from typing import Optional
from contextlib import AsyncExitStack

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    raise ValueError("OPENAI_API_KEY is not set in the .env file")


class MCPMultiServerClient:
    def __init__(self):
        self.exit_stack = AsyncExitStack()
        self.sessions: list[ClientSession] = []
        self.openai = AsyncOpenAI()

    async def connect_to_servers(self, servers: list[tuple[str, list[str]]]):
        
        env = os.environ.copy()
        venv_site_packages = os.path.join(sys.prefix, 'Lib', 'site-packages')
        if 'PYTHONPATH' in env:
            env['PYTHONPATH'] = f"{venv_site_packages}:{env['PYTHONPATH']}"
        else:
            env['PYTHONPATH'] = venv_site_packages
        
        for command, args in servers:
            server_params = StdioServerParameters(command=command, args=args, env=env)
            stdio_transport = await self.exit_stack.enter_async_context(stdio_client(server_params))
            stdio, write = stdio_transport
            session = await self.exit_stack.enter_async_context(ClientSession(stdio, write))
            await session.initialize()
            self.sessions.append(session)

        print("\nConnected to all servers.")
        for i, session in enumerate(self.sessions):
            response = await session.list_tools()
            print(f"Server {i+1} tools:", [tool.name for tool in response.tools])

    async def get_all_tools(self):
        tools = []
        for session in self.sessions:
            response = await session.list_tools()
            for tool in response.tools:
                tools.append({
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.inputSchema
                    }
                })
        return tools

    async def call_tool(self, name: str, arguments: dict) -> str:
        for session in self.sessions:
            try:
                return await session.call_tool(name, arguments)
            except Exception:
                continue
        raise ValueError(f"Tool {name} not found on any server.")

    async def process_query(self, query: str) -> str:
        messages: list[ChatCompletionMessageParam] = [
            {
            "role": "system",
            "content": (
                    "You are a smart assistant that can understand natural language questions and convert them into SQL using the `nlp_to_sql` tool. "
                    "If appropriate, you will execute the generated query using the `query` tool. "
                    "If the user only asks for the query, do not execute it—just return the generated SQL. "
                    "You must refuse to answer anything outside of data querying. Do not answer general questions or provide information that is not relevant to SQL analysis. "
                    "Always provide a brief summary of the result when a query is executed."
                )
            },
            {"role": "user", "content": query}
        ]
        tools = await self.get_all_tools()

        # First call to OpenAI
        response = await self.openai.chat.completions.create(
            model="gpt-4", # Consider making this configurable
            messages=messages,
            tools=tools,
            tool_choice="auto", 
            max_tokens=1000
        )

        response_message = response.choices[0].message
        messages.append(response_message) # Add assistant's reply (potentially with tool calls)

        final_llm_response_content = ""
        tool_output_for_response = None # To store the processed tool output

        if response_message.tool_calls:
            for tool_call in response_message.tool_calls:
                tool_name = tool_call.function.name
                tool_args_str = tool_call.function.arguments
                try:
                    tool_args = json.loads(tool_args_str)
                except json.JSONDecodeError:
                    # Handle malformed JSON from LLM if necessary, or let it raise
                    print(f"Warning: LLM provided malformed JSON for tool arguments: {tool_args_str}")
                    # Potentially try to recover or just return an error message
                    # For now, let's assume it's valid or raise
                    tool_args = json.loads(tool_args_str)


                print(f"Calling tool: {tool_name} with args: {tool_args}")
                try:
                    tool_result_mcp = await self.call_tool(tool_name, tool_args)
                    # Assuming tool_result_mcp.content[0].text is the raw string output
                    raw_tool_output = tool_result_mcp.content[0].text 
                except Exception as e:
                    print(f"Error calling tool {tool_name}: {e}")
                    raw_tool_output = f"Error executing tool {tool_name}: {str(e)}"
                    # You might want to make this a JSON error object too

                # Process the raw tool output (as you were doing)
                try:
                    tool_output_for_response = json.loads(raw_tool_output)
                except json.JSONDecodeError:
                    tool_output_for_response = {"output": raw_tool_output}
                
                # Append tool response to messages for the next OpenAI call
                messages.append(
                    {
                        "tool_call_id": tool_call.id,
                        "role": "tool",
                        "name": tool_name,
                        "content": json.dumps(tool_output_for_response), # OpenAI expects string content
                    }
                )
            
            # Second call to OpenAI to process the tool's response
            print("Sending tool results back to OpenAI for processing...")
            follow_up_response = await self.openai.chat.completions.create(
                model="gpt-4", # Or "gpt-4-1106-preview" etc.
                messages=messages,
                max_tokens=1000 
                # No 'tools' needed here usually, unless you want chained tool calls
            )
            final_llm_response_content = follow_up_response.choices[0].message.content or ""
        else:
            # No tool calls, use the initial response content
            final_llm_response_content = response_message.content or ""

        return json.dumps({
            "json_result": tool_output_for_response, # This will be None if no tool was called
            "summary": final_llm_response_content # This is now the LLM's response *after* tool use (if any)
        }, indent=2)
    
    async def chat_loop(self):
        print("\nMCP Multi-Server Client Started!")
        while True:
            try:
                query = input("\nQuery: ").strip()
                if query.lower() == "quit":
                    break
                response = await self.process_query(query)
                print("\n" + response)
            except Exception as e:
                print(f"\nError: {e}")

    async def cleanup(self):
        await self.exit_stack.aclose()


async def main():
    client = MCPMultiServerClient()
    try:
        await client.connect_to_servers([
            ("npx", ["-y", "@modelcontextprotocol/server-postgres", "postgresql://postgres:postgres123@localhost:5432/BANK"]),
            ("uv", [ "run", "nlu_module.py"])
        ])
        await client.chat_loop()
    finally:
        await client.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
