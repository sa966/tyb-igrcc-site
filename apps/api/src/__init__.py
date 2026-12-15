import os
from typing import Type

from fastapi import Request
from google.protobuf.message import Message
from oguild.log import Logger

from src.utils.serializer import parse_request

from .core.database import Database, database

logger = Logger(
    logger_name="golf", log_level=os.getenv("LOG_LEVEL", "INFO")
).get_logger()


async def get_db():
    return database


def parser(protobuf_class: Type[Message]):
    """
    Dependency injection function for any protobuf request type.
    """

    async def parse_request_inner(request: Request):
        return await parse_request(request, protobuf_class)

    return parse_request_inner
