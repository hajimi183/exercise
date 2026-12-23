from ecom_agent.config.base_settings import BaseSettingsWithEnv


class BrowserSettings(BaseSettingsWithEnv):
    """常驻浏览器 Worker 的连接参数；登录态与页面操作都在 Worker 内。"""

    worker_url: str = "http://127.0.0.1:8931"
    max_concurrent_contexts: int = 2
    request_timeout_seconds: int = 180

    model_config = {"env_prefix": "BROWSER_"}


browser_settings = BrowserSettings()
