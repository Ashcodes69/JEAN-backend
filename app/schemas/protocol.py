from pydantic import BaseModel


class Message(BaseModel):
    v: int
    type: str
    payload: dict
