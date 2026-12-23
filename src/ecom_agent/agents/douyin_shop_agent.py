from ecom_agent.agents.agent_factory import AgentFactory
from ecom_agent.utils.trace_wrapper import trace_wrapper


class DouyinShopAgentFactory(AgentFactory):
    """抖音商城子 Agent：只负责店铺状态读取与上下架动作的语义调度。

    页面操作、登录态和频控都在浏览器 Worker 内，模型只调用 tools/shop.py 的语义工具。
    """

    @property
    def name(self) -> str:
        return "douyin_shop_agent"


douyin_shop_agent_factory = DouyinShopAgentFactory()

factory = douyin_shop_agent_factory.factory

factory_with_trace = trace_wrapper(factory)
