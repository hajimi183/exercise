from typing import Any, TypedDict

from pydantic import BaseModel, Field


class VideoBrief(BaseModel):
    product_title: str = Field(description="商品名称")
    selling_points: list[str] = Field(description="需要覆盖的卖点，按优先级排列")
    audience: str = Field(default="", description="目标人群")
    duration_seconds: int = Field(default=30, description="目标时长，单位秒")
    style: str = Field(default="口播带货", description="视频风格")


class Shot(BaseModel):
    index: int = Field(description="镜头序号，从 0 开始")
    narration: str = Field(description="该镜头口播文案")
    visual_prompt: str = Field(description="该镜头的画面描述，用于生成图像或视频素材")
    duration_seconds: float = Field(description="该镜头时长，单位秒")


class VideoScript(BaseModel):
    hook: str = Field(description="前三秒钩子文案")
    shots: list[Shot] = Field(description="分镜列表")
    caption: str = Field(description="视频发布文案")


class VideoPipelineState(TypedDict, total=False):
    brief: VideoBrief
    script: VideoScript
    assets: dict[str, str]
    final_key: str
    qc: dict[str, Any]
