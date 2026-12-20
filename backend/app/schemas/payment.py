from pydantic import BaseModel, ConfigDict


class CheckoutSessionRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    checkout_url: str
