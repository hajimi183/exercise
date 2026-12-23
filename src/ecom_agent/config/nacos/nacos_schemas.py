from pydantic import BaseModel, Field

from ecom_agent.config.openai_settings import openai_settings


class AgentModelConfig(BaseModel):
    name: str = Field(default=openai_settings.default_model)
    thinking: bool = False
    temperature: float | None = Field(default=None)
    top_p: float | None = Field(default=None)


class MCPServerConfig(BaseModel):
    name: str
    url: str
    disabled_tools: list[str] = Field(default_factory=list)


class AgentSpec(BaseModel):
    name: str
    description: str = Field(default="")
    system_prompt: str = Field(default="")
    model: AgentModelConfig = Field(default_factory=AgentModelConfig)
    mcps: dict[str, MCPServerConfig] = Field(default_factory=dict)
    tools: list[str] = Field(default_factory=list)
    subagents: list[str] = Field(default_factory=list)
    link_prompts: list[str] = Field(default_factory=list)


class ShopConfig(BaseModel):
    shop_id: str
    name: str = Field(default="")
    default_template: str = Field(default="")
    category_whitelist: list[str] = Field(default_factory=list)


class ListingConfig(BaseModel):
    upload_timeout_seconds: int = Field(default=120)
    require_human_confirm: bool = Field(default=True)


class VideoConfig(BaseModel):
    pipeline: str = Field(default="douyin_product_30s")
    resolution: str = Field(default="1080x1920")
    max_duration_seconds: int = Field(default=30)
    tts_voice: str = Field(default="zh-CN-female-01")
    require_human_confirm: bool = Field(default=True)


class EcomConfig(BaseModel):
    shops: list[ShopConfig] = Field(default_factory=list)
    listing: ListingConfig = Field(default_factory=ListingConfig)
    video: VideoConfig = Field(default_factory=VideoConfig)
    selectors_version: str = Field(default="")
