from typing import Annotated

from pydantic import BaseModel, Field

LinkToken = Annotated[str, Field(min_length=10, max_length=1000)]


class UpdatesOut(BaseModel):
    """Where this person's notifications go besides the app."""

    email_available: bool = False  # false until the platform's email account is set up
    email_confirmed: bool = False
    email_on: bool = False
    whatsapp_available: bool = False
    whatsapp_number: str | None = None  # only the last digits
    whatsapp_on: bool = False


class UpdatesIn(BaseModel):
    email_on: bool | None = None
    whatsapp_on: bool | None = None


class LinkTokenIn(BaseModel):
    token: LinkToken


class ChatLink(BaseModel):
    url: str
