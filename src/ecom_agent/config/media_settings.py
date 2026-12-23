from ecom_agent.config.base_settings import BaseSettingsWithEnv


class MediaSettings(BaseSettingsWithEnv):
    """图像、TTS 与视频合成服务。"""

    base_url: str = ""
    api_key: str = ""
    request_timeout_seconds: int = 600

    model_config = {"env_prefix": "MEDIA_"}


media_settings = MediaSettings()
