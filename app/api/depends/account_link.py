from typing import Annotated

from fastapi import Header

from app.validate.api.account_link import AccountLinkPlatform


LinkPlatform = Annotated[AccountLinkPlatform, Header()]
