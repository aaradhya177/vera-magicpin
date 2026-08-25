from typing import Any, Literal

from pydantic import BaseModel, Field


Scope = Literal["category", "merchant", "customer", "trigger"]


class ContextPush(BaseModel):
    scope: Scope
    context_id: str = Field(min_length=1, max_length=255)
    version: int = Field(ge=1)
    payload: dict[str, Any]
    delivered_at: str


class TickRequest(BaseModel):
    now: str
    available_triggers: list[str] = Field(default_factory=list, max_length=100)


class ReplyRequest(BaseModel):
    conversation_id: str
    merchant_id: str | None = None
    customer_id: str | None = None
    from_role: Literal["merchant", "customer"]
    message: str = Field(min_length=1, max_length=5000)
    received_at: str
    turn_number: int = Field(ge=1)


class ComposedContent(BaseModel):
    body: str = Field(min_length=1)
    cta: Literal["binary_yes_no", "open_ended", "none", "multi_choice_slot"]
    rationale: str = Field(min_length=1)


class GeneratedAction(ComposedContent):
    conversation_id: str
    merchant_id: str
    customer_id: str | None = None
    send_as: Literal["vera", "merchant_on_behalf"]
    trigger_id: str
    template_name: str
    template_params: list[str]
    suppression_key: str


class ReplyContent(BaseModel):
    action: Literal["send", "wait", "end"]
    body: str | None = None
    cta: Literal["binary_yes_no", "open_ended", "none", "multi_choice_slot"] | None = None
    wait_seconds: int | None = None
    rationale: str


class GeminiBatchItem(BaseModel):
    trigger_id: str
    body: str
    cta: Literal["binary_yes_no", "open_ended", "none", "multi_choice_slot"]
    rationale: str


class GeminiBatch(BaseModel):
    messages: list[GeminiBatchItem]


class IntentResult(BaseModel):
    intent: Literal["accept", "question", "decline", "hostile", "off_topic", "other"]
    response: str
    cta: Literal["binary_yes_no", "open_ended", "none"]
    rationale: str

