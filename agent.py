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
            {"role": "user", "content": query}
        ]
        tools = await self.get_all_tools()

        response = await self.openai.chat.completions.create(
            model="gpt-4",
            messages=messages,
            tools=tools,
            tool_choice="auto",
            max_tokens=1000
        )

        final_text = []
        result = None

        for choice in response.choices:
            message = choice.message
            if message.content:
                final_text.append(message.content)
            if message.tool_calls:
                for tool_call in message.tool_calls:
                    tool_name = tool_call.function.name
                    tool_args = json.loads(tool_call.function.arguments)

                    result = await self.call_tool(tool_name, tool_args)
                    # tool_response_json = result.content[0].text
                    raw_text = result.content[0].text

                    try:
                        json_result = json.loads(raw_text)
                    except json.JSONDecodeError:
                        json_result = {"output": raw_text}

                    

                    # messages.append({
                    #     "role": "assistant",
                    #     "content": f"[JSON result from tool {tool_name}: {json.dumps(tool_response_json)}]"
                    # })
                    # messages.append({
                    #     "role": "user",
                    #     "content": "Please summarize the result above."
                    # })

                    # follow_up = await self.openai.chat.completions.create(
                    #     model="gpt-4-1106-preview",
                    #     messages=messages,
                    #     max_tokens=1000
                    # )
                    # final_text.append(follow_up.choices[0].message.content)
                    

        return json.dumps({
                    "json_result": json.dumps(json_result),
                    "summary": "\n".join(final_text)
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
