from ecom_agent.agents.agent_factory import AgentFactory
from ecom_agent.utils.trace_wrapper import trace_wrapper


class VideoAgentFactory(AgentFactory):
    """AI 短视频子 Agent：把用户的需求整理成一次短视频生产任务。

    固定阶段的生产流程在 graphs/video_pipeline 里，Agent 只负责判断需求、
    调用 video_pipeline_run 并按结果向用户交付成片链接。
    """

    @property
    def name(self) -> str:
        return "video_agent"


video_agent_factory = VideoAgentFactory()

factory = video_agent_factory.factory

factory_with_trace = trace_wrapper(factory)
