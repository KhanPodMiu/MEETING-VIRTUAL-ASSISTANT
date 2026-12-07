from typing import Annotated

from fastapi import Depends
from starlette.requests import HTTPConnection

from ..container import Container


def get_container(connection: HTTPConnection) -> Container:
    return connection.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]
