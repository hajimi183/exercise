# 浏览器 Worker 当前进展

更新时间：2026-12-24

## 当前结论

项目已经从“Agent 只能向 Worker 地址发送 HTTP 请求”推进到“独立 FastAPI Worker 能使用 Playwright 真正启动并操作系统 Edge”。

目前尚未登录真实抖店后台，也未对真实商品执行创建、发布、上架或下架。用户尚未开通抖音店铺，因此真实店铺控件和完整业务流程仍待后续校准与验收。

## 已完成

| 模块 | 当前状态 | 验证范围 |
| --- | --- | --- |
| FastAPI Worker | 已实现 | 本地健康检查通过，服务地址为 `127.0.0.1:8931` |
| Edge 持久化会话 | 已实现 | 已实际启动可见 Edge 并打开抖店官网 |
| 页面打开、快照、填表、点击 | 已实现，不是占位返回 | 使用本地 HTTP 页面在真实 Edge 中通过集成验证 |
| 全局串行动作锁 | 已实现 | 避免并发请求同时操作同一页面 |
| 登录和人工接管检测 | 已实现基础检测 | 遇到登录页、密码框或登录提示时返回 HTTP 409 |
| 店铺快照、商品状态查询 | 已实现页面读取流程 | 本地商品列表夹具验证通过，真实抖店待验证 |
| 发布、上架、下架确认闸门 | 已实现 | 未显式设置 `confirm=true` 时，在操作页面前返回 HTTP 400 |
| 下架及二次确认弹窗 | 已实现 | 本地商品列表夹具中完成点击、确认和状态回读 |
| 商品创建、更新 | 仅打开对应页面后转人工 | 动态类目、图片和 SKU 表单尚未按真实店铺校准 |

## 代码位置

- `src/ecom_agent/browser_worker/app.py`：FastAPI 服务、健康检查、会话入口、动作接口和异常映射。
- `src/ecom_agent/browser_worker/actions.py`：通用浏览器动作、店铺只读动作、商品状态变更和确认闸门。
- `src/ecom_agent/browser_worker/session.py`：Playwright 持久化 Edge 会话、登录检测和页面快照。
- `src/ecom_agent/browser_worker/settings.py`：Worker 地址、抖店页面、浏览器通道和登录目录配置。
- `src/ecom_agent/browser_worker/__main__.py`：Worker 启动入口。
- `src/ecom_agent/tools/shop.py`：Agent 侧店铺工具，高风险动作增加显式 `confirm` 参数。
- `src/ecom_agent/browser/client.py`：Agent 与 Worker 之间的 `/v1/actions` HTTP 客户端。

## 已实现接口

### 通用浏览器动作

- `browser.open`：打开 HTTP/HTTPS 页面。
- `browser.snapshot`：读取当前 URL、标题和页面文本。
- `browser.fill`：向唯一可见输入控件填值，并回读校验。
- `browser.click`：点击唯一可见元素；为避免通过底层接口绕过写操作保护，同样要求 `confirm=true`。

### 抖店语义动作

- `shop.snapshot`
- `listing.status`
- `listing.create`
- `listing.update`
- `listing.publish`
- `listing.off_shelf`
- `listing.on_shelf`

高风险请求示例：

```json
{
  "shop_id": "店铺ID",
  "action": "listing.off_shelf",
  "payload": {
    "platform_item_ids": ["平台商品ID"],
    "confirm": true
  }
}
```

商品搜索结果不唯一、操作按钮不唯一或页面状态无法确认时，Worker 会停止或返回未验证状态，不会猜测控件、重复点击或伪造成功。

## 已执行验证

2026-12-24 使用本地 HTTP 商品页面和系统 Edge 完成了以下真实浏览器集成验证：

1. 打开页面并核对标题。
2. 填写输入框并回读值。
3. 验证未确认的点击会被拒绝。
4. 确认后点击按钮，并读取页面实际变化。
5. 读取店铺数量文本。
6. 按商家编码搜索商品并读取平台商品 ID。
7. 下架商品、处理二次确认弹窗并等待“已下架”状态出现。

上述验证全部通过。验证对象是本地测试夹具，不代表真实抖店后台已经验收。

## 启动方式

在项目根目录执行：

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
$env:BROWSER_WORKER_PROFILE_DIR="$PWD\.browser-profile"
.\.venv\Scripts\python.exe -m ecom_agent.browser_worker
```

另开 PowerShell 检查服务：

```powershell
curl.exe -sS "http://127.0.0.1:8931/health"
curl.exe -sS -X POST "http://127.0.0.1:8931/v1/session/open"
```

默认使用系统 Edge（`BROWSER_WORKER_CHANNEL=msedge`），不需要另外下载 Chromium。登录状态保存在 `.browser-profile`，该目录已加入 `.gitignore`，不会把 Cookie 或浏览器登录数据提交到仓库。

相关配置示例见 `.env.example`。

## 后续需要真实店铺完成的工作

1. 开通店铺后，在 Worker 打开的 Edge 窗口中人工登录并处理验证码。
2. 校准真实商品列表、搜索框、状态文本和操作按钮。
3. 先验收店铺快照与商品查询等只读动作。
4. 使用专门测试商品校准动态创建和编辑表单。
5. 在明确确认后，分别验收保存草稿、提交审核、下架和重新上架。
6. 只有真实页面回读确认成功后，才把对应动作标记为生产可用。
