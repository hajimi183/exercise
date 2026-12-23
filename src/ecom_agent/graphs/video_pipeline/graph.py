from langgraph.graph import END, START, StateGraph

from ecom_agent.graphs.video_pipeline.nodes import (
    check_video,
    compose,
    generate_script,
    render_assets,
)
from ecom_agent.graphs.video_pipeline.state import VideoPipelineState


def build_video_pipeline():
    builder = StateGraph(VideoPipelineState)
    builder.add_node("script", generate_script)
    builder.add_node("assets", render_assets)
    builder.add_node("compose", compose)
    builder.add_node("qc", check_video)

    builder.add_edge(START, "script")
    builder.add_edge("script", "assets")
    builder.add_edge("assets", "compose")
    builder.add_edge("compose", "qc")
    builder.add_edge("qc", END)
    return builder.compile()


graph = build_video_pipeline()
