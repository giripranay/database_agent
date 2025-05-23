#!/usr/bin/env python3

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
import mcp.types as types
from mcp.client import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("mcp-config-client")

class ConfigurableMCPClient:
    def __init__(self, config_path: str = None):
        self.sessions: Dict[str, ClientSession] = {}
        self.config_path = config_path or self.get_default_config_path()
        self.config = {}
        
    def get_default_config_path(self) -> str:
        """Get default configuration file path"""
        home = Path.home()
        
        # Try different locations based on OS
        possible_paths = [
            home / ".config" / "mcp-client" / "config.json",
            home / ".mcp-client" / "config.json", 
            home / "mcp-client-config.json",
            Path.cwd() / "mcp-client-config.json"
        ]
        
        for path in possible_paths:
            if path.exists():
                return str(path)
        
        # Return the first default location if none exist
        return str(possible_paths[0])
    
    def load_config(self) -> bool:
        """Load configuration from file"""
        try:
            if os.path.exists(self.config_path):
                with open(self.config_path, 'r') as f:
                    self.config = json.load(f)
                logger.info(f"Loaded configuration from: {self.config_path}")
                return True
            else:
                logger.warning(f"Configuration file not found: {self.config_path}")
                return False
        except Exception as e:
            logger.error(f"Failed to load configuration: {e}")
            return False
    
    def save_config(self) -> bool:
        """Save current configuration to file"""
        try:
            # Ensure directory exists
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            
            with open(self.config_path, 'w') as f:
                json.dump(self.config, f, indent=2)
            logger.info(f"Configuration saved to: {self.config_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to save configuration: {e}")
            return False
    
    def create_sample_config(self):
        """Create a sample configuration file"""
        sample_config = {
            "mcpServers": {
                "postgres": {
                    "command": "python",
                    "args": ["/path/to/postgres_mcp_server.py"],
                    "env": {
                        "POSTGRES_HOST": "localhost",
                        "POSTGRES_PORT": "5432",
                        "POSTGRES_DB": "mydb",
                        "POSTGRES_USER": "postgres",
                        "POSTGRES_PASSWORD": "password"
                    }
                },
                "filesystem": {
                    "command": "npx",
                    "args": ["-y", "@modelcontextprotocol/server-filesystem", "/tmp"]
                }
            }
        }
        
        self.config = sample_config
        self.save_config()
        print(f"Sample configuration created at: {self.config_path}")
        print("Please edit the configuration file to match your setup.")
    
    async def connect_all_servers(self) -> Dict[str, bool]:
        """Connect to all servers defined in configuration"""
        if not self.config.get("mcpServers"):
            logger.warning("No servers defined in configuration")
            return {}
        
        results = {}
        for server_name, server_config in self.config["mcpServers"].items():
            success = await self.connect_server(server_name, server_config)
            results[server_name] = success
        
        return results
    
    async def connect_server(self, server_name: str, server_config: Dict[str, Any]) -> bool:
        """Connect to a single server"""
        try:
            command = server_config["command"]
            args = server_config.get("args", [])
            env = server_config.get("env", {})
            
            # Merge environment variables
            merged_env = os.environ.copy()
            merged_env.update(env)
            
            # Create server parameters
            server_params = StdioServerParameters(
                command=command,
                args=args,
                env=merged_env
            )
            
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
    
    async def list_tools(self, server_name: str = None) -> Dict[str, List[types.Tool]]:
        """List tools from all servers or a specific server"""
        if server_name:
            if server_name not in self.sessions:
                return {}
            servers_to_check = [server_name]
        else:
            servers_to_check = list(self.sessions.keys())
        
        all_tools = {}
        for srv_name in servers_to_check:
            try:
                session = self.sessions[srv_name]
                response = await session.list_tools()
                all_tools[srv_name] = response.tools
            except Exception as e:
                logger.error(f"Failed to list tools from {srv_name}: {e}")
                all_tools[srv_name] = []
        
        return all_tools
    
    async def call_tool(self, server_name: str, tool_name: str, arguments: Dict[str, Any] = None) -> Optional[str]:
        """Call a tool and return formatted output"""
        if server_name not in self.sessions:
            return f"Server '{server_name}' not connected"
        
        try:
            session = self.sessions[server_name]
            response = await session.call_tool(tool_name, arguments or {})
            
            # Format the response
            if response.content:
                result_parts = []
                for item in response.content:
                    if hasattr(item, 'text'):
                        result_parts.append(item.text)
                    else:
                        result_parts.append(str(item))
                return "\n".join(result_parts)
            else:
                return "Tool executed successfully (no output)"
                
        except Exception as e:
            return f"Error calling tool {tool_name}: {str(e)}"
    
    async def disconnect_all(self):
        """Disconnect from all servers"""
        for server_name in list(self.sessions.keys()):
            try:
                await self.sessions[server_name].close()
                logger.info(f"Disconnected from: {server_name}")
            except Exception as e:
                logger.error(f"Error disconnecting from {server_name}: {e}")
        
        self.sessions.clear()

class MCPAgent:
    """A simple AI agent that can use MCP tools"""
    
    def __init__(self, client: ConfigurableMCPClient):
        self.client = client
        self.available_tools = {}
    
    async def initialize(self):
        """Initialize the agent and discover available tools"""
        # Load available tools from all servers
        self.available_tools = await self.client.list_tools()
        
        print("🤖 MCP Agent initialized!")
        print(f"Connected to {len(self.client.sessions)} servers:")
        for server_name, tools in self.available_tools.items():
            print(f"  • {server_name}: {len(tools)} tools available")
    
    async def execute_task(self, task_description: str):
        """Execute a task using available MCP tools"""
        print(f"\n🎯 Executing task: {task_description}")
        
        # This is a simple rule-based approach
        # In a real implementation, you'd use an LLM to plan and execute
        
        task_lower = task_description.lower()
        
        # Database-related tasks
        if any(keyword in task_lower for keyword in ['database', 'sql', 'query', 'table', 'postgres']):
            await self.handle_database_task(task_description)
        
        # File-related tasks
        elif any(keyword in task_lower for keyword in ['file', 'read', 'write', 'directory', 'folder']):
            await self.handle_file_task(task_description)
        
        else:
            print("🤔 I'm not sure how to handle this task. Available capabilities:")
            await self.show_capabilities()
    
    async def handle_database_task(self, task: str):
        """Handle database-related tasks"""
        if 'postgres' not in self.client.sessions:
            print("❌ PostgreSQL server not connected")
            return
        
        task_lower = task.lower()
        
        if 'connect' in task_lower:
            print("💡 I can help you connect to a database. Use the connect_postgres tool.")
            print("Example: connect_postgres {\"database\":\"mydb\",\"user\":\"postgres\",\"password\":\"secret\"}")
        
        elif 'list tables' in task_lower or 'show tables' in task_lower:
            print("📋 Listing tables...")
            result = await self.client.call_tool('postgres', 'list_tables')
            print(result)
        
        elif 'describe' in task_lower:
            print("💡 To describe a table, use: describe_table {\"table_name\":\"your_table\"}")
        
        elif 'sample' in task_lower or 'preview' in task_lower:
            print("💡 To get sample data, use: get_table_sample {\"table_name\":\"your_table\",\"limit\":10}")
        
        else:
            print("💡 Available database operations:")
            if 'postgres' in self.available_tools:
                for tool in self.available_tools['postgres']:
                    print(f"  • {tool.name}: {tool.description}")
    
    async def handle_file_task(self, task: str):
        """Handle file-related tasks"""
        print("📁 File operations would be handled here")
        print("💡 Connect a filesystem MCP server to enable file operations")
    
    async def show_capabilities(self):
        """Show all available capabilities"""
        print("\n🛠️  Available Tools by Server:")
        for server_name, tools in self.available_tools.items():
            print(f"\n{server_name}:")
            for tool in tools:
                print(f"  • {tool.name}: {tool.description}")
    
    async def interactive_mode(self):
        """Start interactive mode"""
        print("\n🚀 Interactive MCP Agent")
        print("Describe what you want to do, or type 'help' for commands")
        print("Type 'quit' to exit")
        print("-" * 50)
        
        while True:
            try:
                user_input = input("\n🤖 What would you like me to do? ").strip()
                
                if not user_input:
                    continue
                
                if user_input.lower() in ['quit', 'exit']:
                    print("👋 Goodbye!")
                    break
                
                elif user_input.lower() == 'help':
                    await self.show_help()
                
                elif user_input.lower() == 'capabilities':
                    await self.show_capabilities()
                
                elif user_input.startswith('call '):
                    # Direct tool call: call server_name tool_name {"arg": "value"}
                    await self.handle_direct_call(user_input[5:])
                
                else:
                    await self.execute_task(user_input)
                    
            except KeyboardInterrupt:
                print("\n👋 Goodbye!")
                break
            except Exception as e:
                print(f"❌ Error: {e}")
    
    async def handle_direct_call(self, call_str: str):
        """Handle direct tool calls"""
        try:
            parts = call_str.split(' ', 2)
            if len(parts) < 2:
                print("Usage: call <server> <tool> [json_args]")
                return
            
            server_name = parts[0]
            tool_name = parts[1]
            args = {}
            
            if len(parts) > 2:
                args = json.loads(parts[2])
            
            result = await self.client.call_tool(server_name, tool_name, args)
            print(f"📤 Result:\n{result}")
            
        except Exception as e:
            print(f"❌ Error in direct call: {e}")
    
    async def show_help(self):
        """Show help information"""
        help_text = """
🤖 MCP Agent Help
================

Natural Language Commands:
• "List tables in the database"
• "Connect to the database" 
• "Show me a sample of data from users table"
• "Describe the structure of the orders table"

Direct Tool Calls:
• call <server> <tool> [json_args]
• Example: call postgres list_tables
• Example: call postgres execute_query {"query": "SELECT * FROM users LIMIT 5"}

Other Commands:
• capabilities - Show all available tools
• help - Show this help
• quit/exit - Exit the agent
        """
        print(help_text)

async def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description="MCP Configuration Client")
    parser.add_argument("--config", help="Path to configuration file")
    parser.add_argument("--create-config", action="store_true", help="Create sample configuration")
    parser.add_argument("--agent", action="store_true", help="Start in agent mode")
    
    args = parser.parse_args()
    
    # Create client
    client = ConfigurableMCPClient(args.config)
    
    # Create sample config if requested
    if args.create_config:
        client.create_sample_config()
        return
    
    # Load configuration
    if not client.load_config():
        print("❌ Failed to load configuration. Create one with --create-config")
        return
    
    try:
        # Connect to all servers
        print("🔌 Connecting to MCP servers...")
        results = await client.connect_all_servers()
        
        successful_connections = sum(1 for success in results.values() if success)
        print(f"✅ Connected to {successful_connections}/{len(results)} servers")
        
        if successful_connections == 0:
            print("❌ No servers connected. Check your configuration.")
            return
        
        # Start agent or interactive mode
        if args.agent:
            agent = MCPAgent(client)
            await agent.initialize()
            await agent.interactive_mode()
        else:
            # Simple tool listing
            all_tools = await client.list_tools()
            print("\n🛠️  Available Tools:")
            for server_name, tools in all_tools.items():
                print(f"\n{server_name}:")
                for tool in tools:
                    print(f"  • {tool.name}: {tool.description}")
        
    finally:
        await client.disconnect_all()

if __name__ == "__main__":
    asyncio.run(main())