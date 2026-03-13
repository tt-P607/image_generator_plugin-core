# NovelAI 图片生成插件

基于 NovelAI/IdleCloud API 的 AI 图片生成插件，支持文生图、图生图以及 Vibe 参考图功能。

## 功能特性

- **文生图**: 根据英文提示词生成高质量AI图片
- **图生图**: 基于引用图片进行编辑和重绘
- **Vibe 参考图**: 使用参考图控制生成图片的风格和特征
- **多API Key轮换**: 支持配置多个API Key，自动轮换使用
- **权限控制**: 支持群组和用户白名单
- **冷却机制**: 防止API滥用

## 安装

1. 将插件文件夹放置到 `Bot/plugins/` 目录下
2. 安装依赖：
```bash
pip install -r requirements.txt
```

## 配置

首次启动时会自动生成配置文件 `config/image_generator_plugin/config.toml`

### 必需配置

```toml
[api]
# 至少配置一个API Key
api_keys = ["your_api_key_here"]
```

### 可选配置

```toml
[api]
# 账号密码（用于Vibe编码，可选）
username = "your_username"
password = "your_password"

[generation]
# 绘图模型
model = "nai-diffusion-4-5-curated"

# 画布分辨率
resolution = "1024x1024"

# 其他生成参数...

[permissions]
# 允许使用的群组（为空则所有群可用）
allowed_groups = []

# 允许私聊使用的用户（为空则所有私聊可用）
allowed_users = []
```

## 使用方法

### 命令使用

#### 文生图
```
/nai_image masterpiece, best quality, 1girl, long hair
```

#### 图生图
引用一张图片后使用：
```
/nai_edit white cat, masterpiece 0.7
```
其中 0.7 是重绘强度（可选，范围 0.1-0.99）

#### Vibe 管理
```
/nai_vibe list              # 列出素材库文件
/nai_vibe add 文件名        # 加载素材
/nai_vibe status            # 查看当前状态
/nai_vibe clear             # 清空设置
/nai_vibe info              # 查询账号信息
```

### AI 自动调用

插件提供了 Action 接口，AI 可以在对话中自动调用图片生成功能：

- 当用户说"帮我画一张图"、"生成一个xxx的图片"时，AI 会自动调用生成功能
- AI 会将用户的中文描述转换为英文标签格式
- 支持图生图模式，当用户发送图片并要求修改时自动识别

## Vibe 素材

将 Vibe 素材文件（支持 .png, .jpg, .json, .naiv4vibe 等格式）放置到 `vibes/` 目录下，即可通过命令加载使用。

Vibe 会影响后续生成的图片风格和特征，最多可同时加载 4 个。

## 目录结构

```
image_generator_plugin/
├── __init__.py              # 插件元数据
├── plugin.py                # 插件主类
├── requirements.txt         # 依赖列表
├── README.md               # 说明文档
├── actions/                # 动作层（AI调用）
│   ├── __init__.py
│   └── image_action.py
├── commands/               # 命令层（用户命令）
│   ├── __init__.py
│   └── image_command.py
├── services/               # 服务层（业务逻辑）
│   ├── __init__.py
│   ├── manager.py
│   └── image_service.py
├── temp_images/            # 临时图片目录（自动创建）
└── vibes/                  # Vibe素材目录（自动创建）
```

## 提示词格式

本插件使用 NovelAI 风格的标签格式：

- **必须使用英文标签**，用逗号分隔
- **建议添加画质标签**: `masterpiece, best quality, high resolution`
- **描述主体**: `1girl, 1boy` 等
- **描述特征**: `long hair, blue eyes, white dress`
- **描述场景**: `outdoor, city, sunset`

示例：
```
masterpiece, best quality, 1girl, long hair, blue eyes, white dress, garden, flowers, sunlight
```

## 重绘强度说明

图生图的重绘强度(strength)控制修改程度：

- **0.1-0.3**: 轻微调整，几乎保持原样
- **0.4-0.6**: 微调细节，如添加配饰、调整表情
- **0.7-0.8**: 中等修改，如改变颜色、发型
- **0.85-0.95**: 大幅修改，如改变背景、姿势
- **0.99**: 几乎完全重绘

## 权限说明

插件需要以下权限：
- `plugin.image_generator_plugin.command.use`: 使用图片生成命令的权限

## 常见问题

### 1. API Key 在哪里获取？
访问 [IdleCloud](https://idlecloud.cc) 注册账号并获取 API Key。

### 2. 为什么需要账号密码？
账号密码用于登录以使用 Vibe 编码功能，这是可选的。如果不需要使用 Vibe 编码，可以留空。

### 3. 生成速度很慢？
生成速度取决于 API 服务器状态和参数设置（如 steps 步数）。可以适当降低 steps 提高速度。

### 4. 提示"请求频繁"？
触发了冷却机制或 API 限流。可以在配置中调整冷却时间，或配置多个 API Key 轮换使用。

## 已知限制

### 图生图功能（待实现）
由于框架当前的消息系统尚不支持获取引用消息中的图片，**图生图功能暂时无法使用**。

需要实现以下功能：
1. 在 PlusCommand 中获取引用消息的图片
2. 在 BaseAction 中从消息上下文获取图片

等待框架更新后，可以实现 `_extract_image_from_reply()` 和 `_extract_image_from_context()` 方法。

### 当前可用功能
- ✅ 文生图（完全可用）
- ❌ 图生图（待框架支持）
- ✅ Vibe 管理（完全可用）
- ✅ 账号信息查询（完全可用）

## 更新日志

### v2.0.0 (2024-12-14)
- 从 astrbot 框架迁移到新框架
- 重构插件架构，使用 BasePlugin + PlusCommand + BaseAction 模式
- 分离服务层、命令层、动作层
- 使用框架实际存在的API，移除所有虚构代码
- 图生图功能标记为待实现（等待框架支持）
- 优化错误处理和日志记录

## 许可证

AGPL-v3.0

## 致谢

- 原插件作者：长安某
- 重构适配：AI Assistant
- NovelAI API 提供：IdleCloud
