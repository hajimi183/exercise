import json
from typing import Any, cast

from langchain_core.messages import HumanMessage, SystemMessage

from ecom_agent.config.nacos.nacos_config import get_config
from ecom_agent.config.nacos.nacos_schemas import EcomConfig
from ecom_agent.graphs.video_pipeline.state import VideoPipelineState, VideoScript
from ecom_agent.media.client import compose_video, generate_assets
from ecom_agent.utils.create_model import create_model

_SCRIPT_SYSTEM_PROMPT = """你是抖音带货短视频编导。
根据商品 brief 输出分镜脚本：前三秒必须给出钩子，逐个镜头写口播和画面描述，
镜头时长之和不超过目标时长，不编造商品参数。"""


async def generate_script(state: VideoPipelineState) -> dict[str, Any]:
    brief = state["brief"]
    model = create_model().with_structured_output(VideoScript)
    script = await model.ainvoke(
        [
            SystemMessage(content=_SCRIPT_SYSTEM_PROMPT),
            HumanMessage(content=json.dumps(brief.model_dump(), ensure_ascii=False)),
        ]
    )
    script = cast(VideoScript, script)
    return {"script": script}


async def render_assets(state: VideoPipelineState) -> dict[str, Any]:
    video_config = (await get_config("ecom_config", EcomConfig)).video
    script = state["script"]
    assets = await generate_assets(
        [shot.model_dump() for shot in script.shots], video_config.tts_voice
    )
    return {"assets": assets}


async def compose(state: VideoPipelineState) -> dict[str, Any]:
    video_config = (await get_config("ecom_config", EcomConfig)).video
    final_key = await compose_video(
        state["assets"],
        resolution=video_config.resolution,
        max_duration_seconds=video_config.max_duration_seconds,
    )
    return {"final_key": final_key}


async def check_video(state: VideoPipelineState) -> dict[str, Any]:
    video_config = (await get_config("ecom_config", EcomConfig)).video
    script = state["script"]
    assets = state["assets"]

    missing = [shot.index for shot in script.shots if str(shot.index) not in assets]
    if missing:
        raise ValueError(f"缺少镜头素材：{missing}")

    total_seconds = sum(shot.duration_seconds for shot in script.shots)
    if total_seconds > video_config.max_duration_seconds:
        raise ValueError(
            f"分镜总时长 {total_seconds} 秒超过上限 {video_config.max_duration_seconds} 秒"
        )

    return {
        "qc": {
            "shot_count": len(script.shots),
            "total_seconds": total_seconds,
            "final_key": state.get("final_key", ""),
        }
    }
