# 插件迁移说明

## 从 astrbot 到新框架的迁移

本插件从 astrbot 框架迁移而来，以下是主要的架构变化：

### 框架差异对比

| 功能 | astrbot | 新框架 |
|------|---------|--------|
| 插件注册 | `@register()` | `@register_plugin` + `BasePlugin` |
| 配置系统 | `config.get()` | TOML 配置文件 + `get_config()` |
| 命令处理 | `@filter.command()` | `PlusCommand` 类 |
| AI 工具 | `@filter.llm_tool()` | `BaseAction` 类 |
| 消息发送 | `yield event.plain_result()` | `await self.send_text()` |
| 图片发送 | `yield event.chain_result([Image])` | `await self.send_image(base64)` |
| 用户ID获取 | `event.get_sender_id()` | `self.message.user_info.user_id` (Command)<br>`self.user_id` (Action) |
| 群组ID获取 | `event.message_obj.group_id` | `self.message.group_info.group_id` (Command)<br>`self.group_id` (Action) |

### 插件结构

```
image_generator_plugin/
├── __init__.py           # 插件元数据
├── plugin.py             # 插件主类 (BasePlugin)
├── requirements.txt      # 依赖
├── README.md            # 文档
├── MIGRATION.md         # 本文件
├── services/            # 服务层
│   ├── manager.py       # 服务管理器
│   └── image_service.py # 核心业务逻辑
├── commands/            # 命令层 (PlusCommand)
│   └── image_command.py # 用户命令处理
└── actions/             # 动作层 (BaseAction)
    └── image_action.py  # AI 调用接口
```

### 关键代码示例

#### 1. 插件主类
```python
@register_plugin
class ImageGeneratorPlugin(BasePlugin):
    async def on_enable(self) -> bool:
        # 创建并注册服务
        self.image_service = ImageGeneratorService(...)
        register_service("image_generator", self.image_service)
        return True
    
    def get_plugin_components(self) -> list[tuple[ComponentInfo, type]]:
        # 返回命令和动作组件
        return [(Command.get_plus_command_info(), Command), ...]
```

#### 2. 命令处理
```python
class ImageGeneratorCommand(PlusCommand):
    command_name = "nai_image"
    command_description = "生成图片"
    
    async def execute(self, args: CommandArgs):
        # 从 self.message 获取用户信息
        user_id = str(self.message.user_info.user_id)
        group_id = str(self.message.group_info.group_id) if self.message.group_info else None
        
        # 发送消息
        await self.send_text("正在生成...")
        
        # 发送图片 (base64)
        await self.send_image(base64_data)
        
        return True, "完成", True
```

#### 3. AI 动作
```python
class ImageGeneratorAction(BaseAction):
    action_name = "generate_image"
    
    async def execute(self, prompt: str, **kwargs):
        # 从 self 获取用户信息（BaseAction 已有这些属性）
        user_id = str(self.user_id) if self.user_id else ""
        group_id = str(self.group_id) if self.group_id else None
        
        # 调用服务
        success, msg, path = await self.image_service.generate_image(...)
        
        # 发送图片
        with open(path, "rb") as f:
            img_b64 = base64.b64encode(f.read()).decode("utf-8")
        await self.send_image(img_b64)
        
        return True, "成功"
```

### 未实现功能

由于框架限制，以下功能暂未实现：

1. **图生图** - 需要框架支持获取引用消息中的图片
2. **消息引用** - 需要框架提供引用消息的 API

这些功能的接口已预留，等框架支持后可以快速实现。

### 测试建议

1. 先测试文生图功能：`/nai_image masterpiece, 1girl`
2. 测试 Vibe 管理：`/nai_vibe list`
3. 测试账号查询：`/nai_vibe info`
4. 让 AI 自动调用（说"帮我生成一张图片"）

### 注意事项

- 所有图片都通过 base64 发送，框架会自动处理
- 用户ID和群组ID都转换为字符串格式
- 服务层不依赖框架，保持独立性
- 错误处理和日志记录已优化

## 开发者参考

如果你要开发类似的插件：

1. 继承 `BasePlugin` 创建插件主类
2. 继承 `PlusCommand` 处理用户命令
3. 继承 `BaseAction` 提供 AI 调用接口
4. 使用服务层封装核心业务逻辑
5. 通过 `register_service()` 在组件间共享服务
6. 使用 `send_text()`, `send_image()` 等 API 发送消息
7. 从 `self.message` (Command) 或实例属性 (Action) 获取上下文信息

## 相关资源

- 参考插件：`image_sender_plugin`, `tts_voice_plugin`
- 框架文档：查看 `src/plugin_system/base/` 目录
- 原始插件：img 插件 (astrbot 框架)
