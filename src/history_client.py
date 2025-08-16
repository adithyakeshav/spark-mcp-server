"""
Spark History Server HTTP Client

HTTP client for connecting to and retrieving data from Spark History Server REST API.
"""

import asyncio
import logging
from typing import Dict, Any, Optional, List
import aiohttp
import json


class SparkHistoryClient:
    """HTTP client for Spark History Server REST API."""

    def __init__(self, config: Dict[str, Any]):
        """Initialize the History Server client."""
        self.config = config['spark_history_server']
        self.base_url = self.config['url'].rstrip('/')
        self.timeout = self._parse_timeout(self.config.get('timeout', '30s'))
        self.ssl_verify = self.config.get('ssl_verify', True)
        self.auth = self._setup_auth()

        self.logger = logging.getLogger(__name__)
        self.session: Optional[aiohttp.ClientSession] = None

    def _parse_timeout(self, timeout_str: str) -> float:
        """Parse timeout string like '30s', '1m', '2h' into seconds."""
        if timeout_str.endswith('s'):
            return float(timeout_str[:-1])
        elif timeout_str.endswith('m'):
            return float(timeout_str[:-1]) * 60
        elif timeout_str.endswith('h'):
            return float(timeout_str[:-1]) * 3600
        else:
            return float(timeout_str)

    def _setup_auth(self) -> Optional[aiohttp.BasicAuth]:
        """Setup authentication if configured."""
        auth_config = self.config.get('auth')
        if not auth_config:
            return None

        auth_type = auth_config.get('type')
        if auth_type == 'basic':
            username = auth_config.get('username')
            password = auth_config.get('password')
            if username and password:
                return aiohttp.BasicAuth(username, password)
        elif auth_type == 'bearer':
            # Bearer token will be handled in headers
            pass

        return None

    def _get_headers(self) -> Dict[str, str]:
        """Get HTTP headers including authentication."""
        headers = {
            'Accept': 'application/json',
            'User-Agent': 'Spark-MCP-Proxy/1.0.0'
        }

        auth_config = self.config.get('auth')
        if auth_config and auth_config.get('type') == 'bearer':
            token = auth_config.get('token')
            if token:
                headers['Authorization'] = f'Bearer {token}'

        return headers

    async def start(self) -> None:
        """Start the HTTP client session."""
        connector = aiohttp.TCPConnector(
            ssl=self.ssl_verify,
            limit=100,
            limit_per_host=30
        )

        timeout = aiohttp.ClientTimeout(total=self.timeout)

        self.session = aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers=self._get_headers(),
            auth=self.auth
        )

        self.logger.info(f"History Server client initialized for {self.base_url}")

    async def stop(self) -> None:
        """Stop the HTTP client session."""
        if self.session:
            await self.session.close()
            self.session = None
            self.logger.info("History Server client stopped")

    async def _make_request(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Make HTTP request to History Server."""
        if not self.session:
            raise RuntimeError("Client not started. Call start() first.")

        url = f"{self.base_url}/api/v1/{endpoint.lstrip('/')}"

        self.logger.debug(f"Making request to: {url}")

        try:
            async with self.session.get(url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    self.logger.debug(f"Request successful: {url}")
                    return data
                else:
                    error_text = await response.text()
                    self.logger.error(f"Request failed: {url} - {response.status}: {error_text}")
                    raise aiohttp.ClientResponseError(
                        request_info=response.request_info,
                        history=response.history,
                        status=response.status,
                        message=error_text
                    )

        except aiohttp.ClientError as e:
            self.logger.error(f"HTTP client error for {url}: {e}")
            raise
        except Exception as e:
            self.logger.error(f"Unexpected error for {url}: {e}")
            raise

    # API Methods - Direct mappings to History Server REST endpoints

    async def get_applications(self, status: Optional[str] = None,
                             min_date: Optional[str] = None,
                             max_date: Optional[str] = None,
                             limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Get list of applications from History Server."""
        params = {}
        if status:
            params['status'] = status
        if min_date:
            params['minDate'] = min_date
        if max_date:
            params['maxDate'] = max_date
        if limit:
            params['limit'] = limit

        return await self._make_request('applications', params)

    async def get_application_info(self, app_id: str) -> Dict[str, Any]:
        """Get detailed information about a specific application."""
        return await self._make_request(f'applications/{app_id}')

    async def get_application_jobs(self, app_id: str) -> List[Dict[str, Any]]:
        """Get jobs for a specific application."""
        return await self._make_request(f'applications/{app_id}/jobs')

    async def get_application_stages(self, app_id: str,
                                   status: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get stages for a specific application."""
        params = {}
        if status:
            params['status'] = status

        return await self._make_request(f'applications/{app_id}/stages', params)

    async def get_application_executors(self, app_id: str) -> List[Dict[str, Any]]:
        """Get executors for a specific application."""
        return await self._make_request(f'applications/{app_id}/executors')

    async def get_application_environment(self, app_id: str) -> Dict[str, Any]:
        """Get environment information for a specific application."""
        return await self._make_request(f'applications/{app_id}/environment')

    async def get_job_info(self, app_id: str, job_id: int) -> Dict[str, Any]:
        """Get detailed information about a specific job."""
        return await self._make_request(f'applications/{app_id}/jobs/{job_id}')

    async def get_stage_info(self, app_id: str, stage_id: int) -> Dict[str, Any]:
        """Get detailed information about a specific stage."""
        return await self._make_request(f'applications/{app_id}/stages/{stage_id}')

    async def get_stage_tasks(self, app_id: str, stage_id: int,
                            offset: Optional[int] = None,
                            length: Optional[int] = None,
                            sort_by: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get tasks for a specific stage."""
        params = {}
        if offset is not None:
            params['offset'] = offset
        if length is not None:
            params['length'] = length
        if sort_by:
            params['sortBy'] = sort_by

        return await self._make_request(f'applications/{app_id}/stages/{stage_id}/tasks', params)

    async def get_stage_attempts(self, app_id: str, stage_id: int) -> List[Dict[str, Any]]:
        """Get stage attempts for a specific stage."""
        return await self._make_request(f'applications/{app_id}/stages/{stage_id}/attempts')

    async def get_rdd_storage(self, app_id: str) -> List[Dict[str, Any]]:
        """Get RDD storage information for a specific application."""
        return await self._make_request(f'applications/{app_id}/storage/rdd')

    async def get_rdd_info(self, app_id: str, rdd_id: int) -> Dict[str, Any]:
        """Get detailed information about a specific RDD."""
        return await self._make_request(f'applications/{app_id}/storage/rdd/{rdd_id}')

    async def get_sql_queries(self, app_id: str) -> List[Dict[str, Any]]:
        """Get SQL queries executed in a specific application."""
        return await self._make_request(f'applications/{app_id}/sql')

    async def get_sql_execution(self, app_id: str, execution_id: int) -> Dict[str, Any]:
        """Get detailed information about a specific SQL execution."""
        return await self._make_request(f'applications/{app_id}/sql/{execution_id}')

    async def get_streaming_batches(self, app_id: str) -> List[Dict[str, Any]]:
        """Get streaming batches for a specific application."""
        return await self._make_request(f'applications/{app_id}/streaming/batches')

    async def get_streaming_receivers(self, app_id: str) -> List[Dict[str, Any]]:
        """Get streaming receivers for a specific application."""
        return await self._make_request(f'applications/{app_id}/streaming/receivers')

    async def health_check(self) -> bool:
        """Check if History Server is accessible."""
        try:
            await self.get_applications(limit=1)
            return True
        except Exception as e:
            self.logger.error(f"Health check failed: {e}")
            return False
