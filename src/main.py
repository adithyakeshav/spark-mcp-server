#!/usr/bin/env python3
"""
Spark History Server MCP Proxy - Main Entry Point

A lightweight proxy server that exposes Spark History Server data through MCP tools.
"""

import argparse
import asyncio
import json
import logging
import sys
import os
from pathlib import Path
from typing import Dict, Any, List, Sequence

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent
from history_client import SparkHistoryClient

# Global variables for configuration and clients
config: Dict[str, Any] = {}
history_client: SparkHistoryClient = None
logger = logging.getLogger(__name__)


def load_config(config_path: str) -> Dict[str, Any]:
    """Load configuration from JSON file."""
    try:
        with open(config_path, 'r') as f:
            config = json.load(f)

        # Expand environment variables
        config = expand_env_vars(config)

        # Validate required fields
        validate_config(config)

        return config

    except FileNotFoundError:
        logger.error(f"Configuration file not found: {config_path}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON in configuration file: {e}")
        sys.exit(1)
    except ValueError as e:
        logger.error(f"Configuration validation failed: {e}")
        sys.exit(1)


def expand_env_vars(obj: Any) -> Any:
    """Recursively expand environment variables in configuration."""
    import re

    if isinstance(obj, dict):
        return {k: expand_env_vars(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [expand_env_vars(item) for item in obj]
    elif isinstance(obj, str):
        # Replace ${VAR} patterns with environment variables
        pattern = r'\$\{([^}]+)\}'
        def replace_var(match):
            var_name = match.group(1)
            return os.getenv(var_name, match.group(0))
        return re.sub(pattern, replace_var, obj)
    else:
        return obj


def validate_config(config: Dict[str, Any]) -> None:
    """Validate configuration has required fields."""
    required_fields = {
        'spark_history_server': ['url']
    }

    for section, fields in required_fields.items():
        if section not in config:
            raise ValueError(f"Missing required section: {section}")

        for field in fields:
            if field not in config[section]:
                raise ValueError(f"Missing required field: {section}.{field}")

    # Validate URL format
    url = config['spark_history_server']['url']
    if not url.startswith(('http://', 'https://')):
        raise ValueError(f"Invalid History Server URL: {url}")


def setup_logging(config: Dict[str, Any]) -> None:
    """Setup logging based on configuration."""
    logging_config = config.get('logging', {})

    # Set log level
    level = logging_config.get('level', 'INFO').upper()
    log_level = getattr(logging, level, logging.INFO)

    # Configure root logger
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stderr)  # MCP uses stderr for logging
        ]
    )


# Create MCP server instance
app = Server("spark-history-server")


@app.list_tools()
async def list_tools() -> List[Tool]:
    """List available MCP tools."""
    return [
        Tool(
            name="get_applications",
            description="Get list of Spark applications from History Server",
            inputSchema={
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
            }
        ),
        Tool(
            name="get_application_info",
            description="Get detailed information about a specific Spark application",
            inputSchema={
                "type": "object",
                "properties": {
                    "app_id": {
                        "type": "string",
                        "description": "Spark application ID (e.g., 'app-20241201120000-0001')",
                        "pattern": "^(app-[0-9]{14}-[0-9]{4}|local-[0-9]+)$"
                    }
                },
                "required": ["app_id"]
            }
        ),
        Tool(
            name="get_application_jobs",
            description="Get jobs for a specific Spark application",
            inputSchema={
                "type": "object",
                "properties": {
                    "app_id": {
                        "type": "string",
                        "description": "Spark application ID",
                        "pattern": "^(app-[0-9]{14}-[0-9]{4}|local-[0-9]+)$"
                    }
                },
                "required": ["app_id"]
            }
        ),
        Tool(
            name="get_application_stages",
            description="Get stages for a specific Spark application",
            inputSchema={
                "type": "object",
                "properties": {
                    "app_id": {
                        "type": "string",
                        "description": "Spark application ID",
                        "pattern": "^(app-[0-9]{14}-[0-9]{4}|local-[0-9]+)$"
                    },
                    "status": {
                        "type": "string",
                        "description": "Filter stages by status",
                        "enum": ["active", "complete", "failed", "pending"]
                    }
                },
                "required": ["app_id"]
            }
        )
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> Sequence[TextContent]:
    """Handle tool calls."""
    global history_client, logger
    
    try:
        if name == "get_applications":
            status = arguments.get('status')
            limit = arguments.get('limit', 100)
            
            logger.info(f"Getting applications: status={status}, limit={limit}")
            
            applications = await history_client.get_applications(
                status=status,
                limit=limit
            )
            
            result = {
                "success": True,
                "data": applications,
                "count": len(applications),
                "message": f"Retrieved {len(applications)} applications"
            }
            
        elif name == "get_application_info":
            app_id = arguments['app_id']
            
            logger.info(f"Getting application info for: {app_id}")
            
            app_info = await history_client.get_application_info(app_id)
            
            result = {
                "success": True,
                "data": app_info,
                "message": f"Retrieved information for application {app_id}"
            }
            
        elif name == "get_application_jobs":
            app_id = arguments['app_id']
            
            logger.info(f"Getting jobs for application: {app_id}")
            
            jobs = await history_client.get_application_jobs(app_id)
            
            result = {
                "success": True,
                "data": jobs,
                "count": len(jobs),
                "message": f"Retrieved {len(jobs)} jobs for application {app_id}"
            }
            
        elif name == "get_application_stages":
            app_id = arguments['app_id']
            status = arguments.get('status')
            
            logger.info(f"Getting stages for application: {app_id}, status={status}")
            
            stages = await history_client.get_application_stages(app_id, status=status)
            
            result = {
                "success": True,
                "data": stages,
                "count": len(stages),
                "message": f"Retrieved {len(stages)} stages for application {app_id}"
            }
            
        else:
            result = {
                "success": False,
                "error": f"Unknown tool: {name}",
                "message": "Tool not found"
            }
            
    except Exception as e:
        logger.error(f"Error in tool {name}: {e}")
        result = {
            "success": False,
            "error": str(e),
            "message": f"Failed to execute tool {name}"
        }
    
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def main():
    """Main entry point."""
    global config, history_client, logger
    
    parser = argparse.ArgumentParser(
        description='Spark History Server MCP Proxy'
    )
    parser.add_argument(
        '--config',
        required=True,
        help='Path to configuration file'
    )
    parser.add_argument(
        '--version',
        action='version',
        version='%(prog)s 1.0.0'
    )

    args = parser.parse_args()

    # Load configuration
    config = load_config(args.config)

    # Setup logging
    setup_logging(config)
    
    logger.info("Starting Spark History Server MCP Proxy")
    logger.info(f"Configuration loaded from: {args.config}")

    # Initialize History Server client
    try:
        history_client = SparkHistoryClient(config)
        await history_client.start()
        
        # Check History Server connectivity
        if not await history_client.health_check():
            logger.error("Cannot connect to Spark History Server")
            sys.exit(1)
            
        logger.info(f"Connected to History Server: {config['spark_history_server']['url']}")
        
        # Run MCP server with stdio transport
        async with stdio_server() as (read_stream, write_stream):
            await app.run(
                read_stream,
                write_stream,
                app.create_initialization_options()
            )
            
    except Exception as e:
        logger.error(f"Failed to start server: {e}")
        sys.exit(1)
    finally:
        if history_client:
            await history_client.stop()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Shutdown requested by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)
