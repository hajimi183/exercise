from typing import Any

from langchain.chat_models import init_chat_model

from ecom_agent.config.nacos.nacos_schemas import AgentModelConfig
from ecom_agent.config.openai_settings import openai_settings
from ecom_agent.utils.shared import get_thread_id


def create_model(model_config: AgentModelConfig | None = None):
    """按 AgentSpec 的模型配置创建 OpenAI 兼容聊天模型。"""
    if model_config is None:
        model_config = AgentModelConfig()

    config: dict[str, Any] = {
        "model": model_config.name,
        "model_provider": "openai",
        "extra_body": {"enable_thinking": model_config.thinking},
    }
    if openai_settings.base_url:
        config["base_url"] = openai_settings.base_url
    if openai_settings.api_key:
        config["api_key"] = openai_settings.api_key
    if model_config.temperature is not None:
        config["temperature"] = model_config.temperature
    if model_config.top_p is not None:
        config["top_p"] = model_config.top_p

    thread_id = get_thread_id()
    if thread_id:
        config["default_headers"] = {"x-litellm-session-id": thread_id}

    return init_chat_model(**config)
