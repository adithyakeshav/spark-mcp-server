"""
Spark History Server MCP Server

MCP server that exposes Spark History Server data through standardized MCP tools.
"""

import asyncio
import json
import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from history_client import SparkHistoryClient


@dataclass
class MCPTool:
    """Definition of an MCP tool."""
    name: str
    description: str
    parameters: Dict[str, Any]
    handler: callable


class SparkMCPServer:
    """MCP Server for Spark History Server proxy."""

    def __init__(self, config: Dict[str, Any]):
        """Initialize the MCP server."""
        self.config = config
        self.server_config = config['server']
        self.host = self.server_config['host']
        self.port = self.server_config['port']
        self.timeout = self._parse_timeout(self.server_config.get('timeout', '30s'))

        self.logger = logging.getLogger(__name__)
        self.history_client = SparkHistoryClient(config)
        self.server = None

        # Register MCP tools
        self.tools = self._register_tools()

    def _parse_timeout(self, timeout_str: str) -> float:
        """Parse timeout string into seconds."""
        if timeout_str.endswith('s'):
            return float(timeout_str[:-1])
        elif timeout_str.endswith('m'):
            return float(timeout_str[:-1]) * 60
        elif timeout_str.endswith('h'):
            return float(timeout_str[:-1]) * 3600
        else:
            return float(timeout_str)

    def _register_tools(self) -> Dict[str, MCPTool]:
        """Register all available MCP tools."""
        tools = {}

        # Tool 1: Get Applications
        tools['get_applications'] = MCPTool(
            name='get_applications',
            description='Get list of Spark applications from History Server',
            parameters={
                "type": "object",
                "properties": {
                    "status": {
                        "type": "string",
                        "description": "Filter by application status (completed, running, failed)",
                        "enum": ["completed", "running", "failed"]
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of applications to return",
                        "minimum": 1,
                        "maximum": 1000,
                        "default": 100
                    }
                }
            },
            handler=self._handle_get_applications
        )

        # Tool 2: Get Application Info
        tools['get_application_info'] = MCPTool(
            name='get_application_info',
            description='Get detailed information about a specific Spark application',
            parameters={
                "type": "object",
                "properties": {
                    "app_id": {
                        "type": "string",
                        "description": "Spark application ID (e.g., 'app-20241201120000-0001')",
                        "pattern": "^app-[0-9]{14}-[0-9]{4}$"
                    }
                },
                "required": ["app_id"]
            },
            handler=self._handle_get_application_info
        )

        # Tool 3: Get Application Jobs
        tools['get_application_jobs'] = MCPTool(
            name='get_application_jobs',
            description='Get jobs for a specific Spark application',
            parameters={
                "type": "object",
                "properties": {
                    "app_id": {
                        "type": "string",
                        "description": "Spark application ID",
                        "pattern": "^app-[0-9]{14}-[0-9]{4}$"
                    }
                },
                "required": ["app_id"]
            },
            handler=self._handle_get_application_jobs
        )

        # Tool 4: Get Application Stages
        tools['get_application_stages'] = MCPTool(
            name='get_application_stages',
            description='Get stages for a specific Spark application',
            parameters={
                "type": "object",
                "properties": {
                    "app_id": {
                        "type": "string",
                        "description": "Spark application ID",
                        "pattern": "^app-[0-9]{14}-[0-9]{4}$"
                    },
                    "status": {
                        "type": "string",
                        "description": "Filter stages by status",
                        "enum": ["active", "complete", "failed", "pending"]
                    }
                },
                "required": ["app_id"]
            },
            handler=self._handle_get_application_stages
        )

        return tools

    # Tool Handlers

    async def _handle_get_applications(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle get_applications tool call."""
        try:
            status = params.get('status')
            limit = params.get('limit', 100)

            self.logger.info(f"Getting applications: status={status}, limit={limit}")

            applications = await self.history_client.get_applications(
                status=status,
                limit=limit
            )

            return {
                "success": True,
                "data": applications,
                "count": len(applications),
                "message": f"Retrieved {len(applications)} applications"
            }

        except Exception as e:
            self.logger.error(f"Error in get_applications: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": "Failed to retrieve applications"
            }

    async def _handle_get_application_info(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle get_application_info tool call."""
        try:
            app_id = params['app_id']

            self.logger.info(f"Getting application info for: {app_id}")

            app_info = await self.history_client.get_application_info(app_id)

            return {
                "success": True,
                "data": app_info,
                "message": f"Retrieved information for application {app_id}"
            }

        except Exception as e:
            self.logger.error(f"Error in get_application_info: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": f"Failed to retrieve application info for {params.get('app_id', 'unknown')}"
            }

    async def _handle_get_application_jobs(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle get_application_jobs tool call."""
        try:
            app_id = params['app_id']

            self.logger.info(f"Getting jobs for application: {app_id}")

            jobs = await self.history_client.get_application_jobs(app_id)

            return {
                "success": True,
                "data": jobs,
                "count": len(jobs),
                "message": f"Retrieved {len(jobs)} jobs for application {app_id}"
            }

        except Exception as e:
            self.logger.error(f"Error in get_application_jobs: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": f"Failed to retrieve jobs for application {params.get('app_id', 'unknown')}"
            }

    async def _handle_get_application_stages(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle get_application_stages tool call."""
        try:
            app_id = params['app_id']
            status = params.get('status')

            self.logger.info(f"Getting stages for application: {app_id}, status={status}")

            stages = await self.history_client.get_application_stages(app_id, status=status)

            return {
                "success": True,
                "data": stages,
                "count": len(stages),
                "message": f"Retrieved {len(stages)} stages for application {app_id}"
            }

        except Exception as e:
            self.logger.error(f"Error in get_application_stages: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": f"Failed to retrieve stages for application {params.get('app_id', 'unknown')}"
            }

    # MCP Protocol Implementation

    async def handle_mcp_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Handle incoming MCP request."""
        try:
            # Parse MCP request
            method = request.get('method')
            params = request.get('params', {})

            self.logger.debug(f"MCP request: method={method}, params={params}")

            # Handle different MCP methods
            if method == 'tools/list':
                return await self._handle_list_tools()
            elif method == 'tools/call':
                return await self._handle_call_tool(params)
            elif method == 'ping':
                return {"result": "pong"}
            else:
                return {
                    "error": {
                        "code": -32601,
                        "message": f"Method not found: {method}"
                    }
                }

        except Exception as e:
            self.logger.error(f"Error handling MCP request: {e}")
            return {
                "error": {
                    "code": -32603,
                    "message": f"Internal error: {str(e)}"
                }
            }

    async def _handle_list_tools(self) -> Dict[str, Any]:
        """Handle tools/list MCP request."""
        tools_list = []

        for tool_name, tool in self.tools.items():
            tools_list.append({
                "name": tool.name,
                "description": tool.description,
                "inputSchema": tool.parameters
            })

        return {
            "result": {
                "tools": tools_list
            }
        }

    async def _handle_call_tool(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle tools/call MCP request."""
        tool_name = params.get('name')
        tool_params = params.get('arguments', {})

        if tool_name not in self.tools:
            return {
                "error": {
                    "code": -32602,
                    "message": f"Tool not found: {tool_name}"
                }
            }

        tool = self.tools[tool_name]

        try:
            result = await tool.handler(tool_params)

            return {
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(result, indent=2)
                        }
                    ]
                }
            }

        except Exception as e:
            self.logger.error(f"Error calling tool {tool_name}: {e}")
            return {
                "error": {
                    "code": -32603,
                    "message": f"Tool execution error: {str(e)}"
                }
            }

    # Server Management

    async def start(self) -> None:
        """Start the MCP server."""
        # Start History Server client
        await self.history_client.start()

        # Check History Server connectivity
        if not await self.history_client.health_check():
            raise RuntimeError("Cannot connect to Spark History Server")

        self.logger.info("MCP Server initialized successfully")

    async def serve_forever(self) -> None:
        """Keep server running (simplified - actual implementation would use HTTP/WebSocket)."""
        self.logger.info("MCP Server is running...")
        self.logger.info("Available tools:")
        for tool_name, tool in self.tools.items():
            self.logger.info(f"  - {tool_name}: {tool.description}")

        # Simplified server loop - in real implementation this would handle HTTP/WebSocket connections
        try:
            while True:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            self.logger.info("Server shutdown requested")

    async def stop(self) -> None:
        """Stop the MCP server."""
        await self.history_client.stop()
        self.logger.info("MCP Server stopped")

    # Testing/Demo Methods

    async def demo_tools(self) -> None:
        """Demo method to test all tools."""
        self.logger.info("=== MCP Tools Demo ===")

        try:
            # Test get_applications
            self.logger.info("Testing get_applications...")
            apps_result = await self._handle_get_applications({'limit': 5})
            self.logger.info(f"Applications result: {json.dumps(apps_result, indent=2)}")

            # If we have applications, test other tools
            if apps_result['success'] and apps_result.get('data'):
                app_id = apps_result['data'][0]['id']
                self.logger.info(f"Using application ID for further tests: {app_id}")

                # Test get_application_info
                self.logger.info("Testing get_application_info...")
                info_result = await self._handle_get_application_info({'app_id': app_id})
                self.logger.info(f"Application info result: {json.dumps(info_result, indent=2)}")

                # Test get_application_jobs
                self.logger.info("Testing get_application_jobs...")
                jobs_result = await self._handle_get_application_jobs({'app_id': app_id})
                self.logger.info(f"Jobs result: {json.dumps(jobs_result, indent=2)}")

                # Test get_application_stages
                self.logger.info("Testing get_application_stages...")
                stages_result = await self._handle_get_application_stages({'app_id': app_id})
                self.logger.info(f"Stages result: {json.dumps(stages_result, indent=2)}")

            else:
                self.logger.warning("No applications found - cannot test other tools")

        except Exception as e:
            self.logger.error(f"Demo failed: {e}")

        self.logger.info("=== Demo Complete ===")
