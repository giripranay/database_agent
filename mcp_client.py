#!/usr/bin/env python3

import asyncio
import json
import logging
import subprocess
import sys
from typing import Any, Dict, List, Optional, Union
import mcp.types as types
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters
from mcp.client.stdio import stdio_client

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("mcp-client")

class MCPClient:
    def __init__(self):
        self.sessions: Dict[str, ClientSession] = {}
        self.server_configs: Dict[str, Dict[str, Any]] = {}
        
    async def add_server(self, 
                        server_name: str, 
                        command: str, 
                        args: List[str] = None, 
                        env: Dict[str, str] = None):
        """Add and connect to an MCP server"""
        try:
            # Create server parameters
            server_params = StdioServerParameters(
                command=command,
                args=args or [],
                env=env or {}
            )
            
            # Store server config
            self.server_configs[server_name] = {
                'command': command,
                'args': args or [],
                'env': env or {}
            }
            
            # Create and connect to the server
            stdio_transport = stdio_client(server_params)
            session = ClientSession(stdio_transport[0], stdio_transport[1])
            
            # Initialize the session
            await session.initialize()
            
            # Store the session
            self.sessions[server_name] = session
            
            logger.info(f"Successfully connected to server: {server_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to connect to server {server_name}: {e}")
            return False
    
    async def list_servers(self) -> List[str]:
        """List all connected servers"""
        return list(self.sessions.keys())
    
    async def list_tools(self, server_name: str) -> Optional[List[types.Tool]]:
        """List available tools from a specific server"""
        if server_name not in self.sessions:
            logger.error(f"Server {server_name} not found")
            return None
            
        try:
            session = self.sessions[server_name]
            response = await session.list_tools()
            return response.tools
        except Exception as e:
            logger.error(f"Failed to list tools from {server_name}: {e}")
            return None
    
    async def call_tool(self, 
                       server_name: str, 
                       tool_name: str, 
                       arguments: Dict[str, Any] = None) -> Optional[List[types.TextContent]]:
        """Call a tool on a specific server"""
        if server_name not in self.sessions:
            logger.error(f"Server {server_name} not found")
            return None
            
        try:
            session = self.sessions[server_name]
            response = await session.call_tool(tool_name, arguments or {})
            return response.content
        except Exception as e:
            logger.error(f"Failed to call tool {tool_name} on {server_name}: {e}")
            return None
    
    async def list_resources(self, server_name: str) -> Optional[List[types.Resource]]:
        """List available resources from a specific server"""
        if server_name not in self.sessions:
            logger.error(f"Server {server_name} not found")
            return None
            
        try:
            session = self.sessions[server_name]
            response = await session.list_resources()
            return response.resources
        except Exception as e:
            logger.error(f"Failed to list resources from {server_name}: {e}")
            return None
    
    async def read_resource(self, 
                           server_name: str, 
                           resource_uri: str) -> Optional[List[Union[types.TextContent, types.ImageContent, types.EmbeddedResource]]]:
        """Read a resource from a specific server"""
        if server_name not in self.sessions:
            logger.error(f"Server {server_name} not found")
            return None
            
        try:
            session = self.sessions[server_name]
            response = await session.read_resource(resource_uri)
            return response.contents
        except Exception as e:
            logger.error(f"Failed to read resource {resource_uri} from {server_name}: {e}")
            return None
    
    async def disconnect_server(self, server_name: str):
        """Disconnect from a specific server"""
        if server_name in self.sessions:
            try:
                # Close the session
                await self.sessions[server_name].close()
                del self.sessions[server_name]
                del self.server_configs[server_name]
                logger.info(f"Disconnected from server: {server_name}")
            except Exception as e:
                logger.error(f"Error disconnecting from {server_name}: {e}")
    
    async def disconnect_all(self):
        """Disconnect from all servers"""
        for server_name in list(self.sessions.keys()):
            await self.disconnect_server(server_name)
    
    def format_tool_output(self, content: List[types.TextContent]) -> str:
        """Format tool output for display"""
        if not content:
            return "No output"
            
        result = []
        for item in content:
            if hasattr(item, 'text'):
                result.append(item.text)
            else:
                result.append(str(item))
        
        return "\n".join(result)

class InteractiveMCPClient:
    def __init__(self):
        self.client = MCPClient()
        self.running = True
    
    async def start(self):
        """Start the interactive client"""
        print("🚀 MCP Interactive Client")
        print("Type 'help' for available commands")
        print("Type 'quit' to exit")
        print("-" * 50)
        
        while self.running:
            try:
                command = input("\n> ").strip()
                if not command:
                    continue
                    
                await self.process_command(command)
                
            except KeyboardInterrupt:
                print("\nExiting...")
                break
            except Exception as e:
                print(f"Error: {e}")
        
        await self.client.disconnect_all()
    
    async def process_command(self, command: str):
        """Process user commands"""
        parts = command.split()
        if not parts:
            return
            
        cmd = parts[0].lower()
        
        if cmd == "help":
            self.show_help()
        
        elif cmd == "quit" or cmd == "exit":
            self.running = False
        
        elif cmd == "add-server":
            await self.handle_add_server(parts[1:])
        
        elif cmd == "list-servers":
            await self.handle_list_servers()
        
        elif cmd == "list-tools":
            await self.handle_list_tools(parts[1:])
        
        elif cmd == "call-tool":
            await self.handle_call_tool(parts[1:])
        
        elif cmd == "list-resources":
            await self.handle_list_resources(parts[1:])
        
        elif cmd == "read-resource":
            await self.handle_read_resource(parts[1:])
        
        elif cmd == "disconnect":
            await self.handle_disconnect(parts[1:])
        
        else:
            print(f"Unknown command: {cmd}. Type 'help' for available commands.")
    
    def show_help(self):
        """Show help information"""
        help_text = """
Available Commands:
==================

Server Management:
  add-server <name> <command> [args...]  - Add and connect to an MCP server
  list-servers                           - List all connected servers
  disconnect <server>                    - Disconnect from a server

Tools:
  list-tools <server>                    - List available tools from a server
  call-tool <server> <tool> [json-args] - Call a tool with optional JSON arguments

Resources:
  list-resources <server>                - List available resources from a server
  read-resource <server> <uri>           - Read a resource by URI

General:
  help                                   - Show this help message
  quit, exit                            - Exit the client

Examples:
  add-server postgres python /path/to/postgres_mcp_server.py
  list-tools postgres
  call-tool postgres connect_postgres {"database":"mydb","user":"postgres","password":"secret"}
  call-tool postgres list_tables
  call-tool postgres execute_query {"query":"SELECT * FROM users LIMIT 5"}
        """
        print(help_text)
    
    async def handle_add_server(self, args: List[str]):
        """Handle add-server command"""
        if len(args) < 2:
            print("Usage: add-server <name> <command> [args...]")
            return
        
        server_name = args[0]
        command = args[1]
        server_args = args[2:] if len(args) > 2 else []
        
        success = await self.client.add_server(server_name, command, server_args)
        if success:
            print(f"✅ Connected to server: {server_name}")
        else:
            print(f"❌ Failed to connect to server: {server_name}")
    
    async def handle_list_servers(self):
        """Handle list-servers command"""
        servers = await self.client.list_servers()
        if servers:
            print("Connected Servers:")
            for server in servers:
                print(f"  • {server}")
        else:
            print("No servers connected")
    
    async def handle_list_tools(self, args: List[str]):
        """Handle list-tools command"""
        if not args:
            print("Usage: list-tools <server>")
            return
        
        server_name = args[0]
        tools = await self.client.list_tools(server_name)
        
        if tools:
            print(f"Tools for server '{server_name}':")
            for tool in tools:
                print(f"  • {tool.name}: {tool.description}")
        else:
            print(f"No tools found for server: {server_name}")
    
    async def handle_call_tool(self, args: List[str]):
        """Handle call-tool command"""
        if len(args) < 2:
            print("Usage: call-tool <server> <tool> [json-arguments]")
            return
        
        server_name = args[0]
        tool_name = args[1]
        
        # Parse JSON arguments if provided
        arguments = {}
        if len(args) > 2:
            try:
                arguments = json.loads(" ".join(args[2:]))
            except json.JSONDecodeError as e:
                print(f"Invalid JSON arguments: {e}")
                return
        
        result = await self.client.call_tool(server_name, tool_name, arguments)
        
        if result:
            print(f"Result from {server_name}.{tool_name}:")
            print(self.client.format_tool_output(result))
        else:
            print(f"Failed to call tool: {tool_name}")
    
    async def handle_list_resources(self, args: List[str]):
        """Handle list-resources command"""
        if not args:
            print("Usage: list-resources <server>")
            return
        
        server_name = args[0]
        resources = await self.client.list_resources(server_name)
        
        if resources:
            print(f"Resources for server '{server_name}':")
            for resource in resources:
                print(f"  • {resource.uri}: {resource.name}")
        else:
            print(f"No resources found for server: {server_name}")
    
    async def handle_read_resource(self, args: List[str]):
        """Handle read-resource command"""
        if len(args) < 2:
            print("Usage: read-resource <server> <uri>")
            return
        
        server_name = args[0]
        resource_uri = args[1]
        
        content = await self.client.read_resource(server_name, resource_uri)
        
        if content:
            print(f"Content from {resource_uri}:")
            for item in content:
                if hasattr(item, 'text'):
                    print(item.text)
                else:
                    print(str(item))
        else:
            print(f"Failed to read resource: {resource_uri}")
    
    async def handle_disconnect(self, args: List[str]):
        """Handle disconnect command"""
        if not args:
            print("Usage: disconnect <server>")
            return
        
        server_name = args[0]
        await self.client.disconnect_server(server_name)
        print(f"Disconnected from: {server_name}")

async def main():
    """Main entry point"""
    client = InteractiveMCPClient()
    await client.start()

if __name__ == "__main__":
    asyncio.run(main())