import asyncio
from typing import Any, Dict, Optional

import httpx
from oguild.log import Logger

logger = Logger("http_service").get_logger()


class HttpService:
    """HTTP service with retry logic for external API calls"""

    def __init__(
        self,
        timeout: float = 30.0,
        max_retries: int = 3,
        retry_delay: float = 1.0,
        backoff_factor: float = 2.0,
    ):
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.backoff_factor = backoff_factor

    async def post(
        self,
        url: str,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        **kwargs,
    ) -> httpx.Response:
        """
        Make a POST request with retry logic
        """
        return await self._make_request_with_retry(
            "POST", url, json=json, headers=headers, **kwargs
        )

    async def get(
        self, url: str, headers: Optional[Dict[str, str]] = None, **kwargs
    ) -> httpx.Response:
        """
        Make a GET request with retry logic
        """
        return await self._make_request_with_retry(
            "GET", url, headers=headers, **kwargs
        )

    async def put(
        self,
        url: str,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        **kwargs,
    ) -> httpx.Response:
        """
        Make a PUT request with retry logic
        """
        return await self._make_request_with_retry(
            "PUT", url, json=json, headers=headers, **kwargs
        )

    async def delete(
        self, url: str, headers: Optional[Dict[str, str]] = None, **kwargs
    ) -> httpx.Response:
        """
        Make a DELETE request with retry logic
        """
        return await self._make_request_with_retry(
            "DELETE", url, headers=headers, **kwargs
        )

    async def _make_request_with_retry(
        self, method: str, url: str, **kwargs
    ) -> httpx.Response:
        """
        Make HTTP request with exponential backoff retry logic
        """
        last_exception = None
        delay = self.retry_delay

        for attempt in range(self.max_retries + 1):
            try:
                # Use different timeout for each attempt (increasing)
                timeout = self.timeout + (attempt * 5)

                async with httpx.AsyncClient(timeout=timeout) as client:
                    response = await client.request(method, url, **kwargs)
                    response.raise_for_status()
                    return response

            except (
                httpx.ConnectTimeout,
                httpx.ReadTimeout,
                httpx.ConnectError,
            ) as e:
                last_exception = e
                if attempt < self.max_retries:
                    logger.warning(
                        f"HTTP request failed (attempt {attempt + 1}/{self.max_retries + 1}): {e}. "
                        f"Retrying in {delay:.1f} seconds..."
                    )
                    await asyncio.sleep(delay)
                    delay *= self.backoff_factor
                else:
                    logger.error(
                        f"HTTP request failed after {self.max_retries + 1} attempts: {e}"
                    )

            except httpx.HTTPStatusError as e:
                # Don't retry on HTTP status errors (4xx, 5xx)
                logger.error(
                    f"HTTP status error: {e.response.status_code} - {e.response.text}"
                )
                raise e

            except Exception as e:
                # Don't retry on other exceptions
                logger.error(f"Unexpected error in HTTP request: {e}")
                raise e

        # If we get here, all retries failed
        raise last_exception

    async def post_json(
        self,
        url: str,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        Make a POST request and return JSON response
        """
        response = await self.post(url, json=json, headers=headers, **kwargs)
        return response.json()

    async def get_json(
        self, url: str, headers: Optional[Dict[str, str]] = None, **kwargs
    ) -> Dict[str, Any]:
        """
        Make a GET request and return JSON response
        """
        response = await self.get(url, headers=headers, **kwargs)
        return response.json()

    async def put_json(
        self,
        url: str,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        Make a PUT request and return JSON response
        """
        response = await self.put(url, json=json, headers=headers, **kwargs)
        return response.json()
