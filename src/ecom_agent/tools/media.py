from typing import Any

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from ecom_agent.graphs.video_pipeline.state import VideoBrief


class VideoPipelineInput(BaseModel):
    brief: VideoBrief = Field(description="短视频需求：商品、卖点、人群、时长与风格")


@tool("video_pipeline_run", args_schema=VideoPipelineInput)
async def video_pipeline_run(brief: VideoBrief) -> dict[str, Any]:
    """按分镜脚本生成 AI 短视频：脚本 → 素材 → 合成 → 质检，返回成片对象键。"""
    from ecom_agent.graphs.video_pipeline.graph import build_video_pipeline

    result = await build_video_pipeline().ainvoke({"brief": brief})
    return {
        "final_key": result["final_key"],
        "qc": result["qc"],
        "script": result["script"].model_dump(),
    }
