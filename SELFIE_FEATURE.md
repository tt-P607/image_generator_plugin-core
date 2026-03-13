# AI 自拍功能说明

## 功能概述
新增 `GenerateSelfieAction`，让 AI 可以根据用户的要求自动生成"自己"的照片并发送。

## 关键特性

### 1. **人物特征配置 (character_prompt)**
在配置文件 `config.toml` 中新增：
```toml
[generation]
character_prompt = "1girl, beautiful detailed eyes, long pink hair, blue eyes, elf ears"
```

- **作用**：预设 AI 的角色特征，确保生成的是特定角色，不会生成其他人物
- **可自定义**：根据你的 bot 角色修改这个配置

### 2. **全局串行任务队列 (防429封号)**
```python
# 类级别的任务队列
_task_queue = asyncio.Queue()
_queue_worker_started = False
_queue_lock = asyncio.Lock()
```

- **串行执行**：所有生图任务通过队列排队，一个接一个执行
- **防止封号**：避免并发请求触发 API 429 错误导致账号被封
- **全局共享**：所有服务实例共享同一个队列，确保绝对串行

### 3. **Action 行为优化**
- **只发图片**：不再返回固定的回复模板（如"给你看看我的照片~"）
- **内部提醒**：返回 `[内部：已发送你的照片]` 让 AI 知道已发送，但不会直接发给用户
- **自然回复**：让 AI 根据对话上下文自然回复，更拟人化

### 4. **提示词生成逻辑**
```python
full_prompt = quality_tags + character_base + ", " + scene_part + mood_part + "beautiful lighting, depth of field"
```

- **quality_tags**: 质量标签（masterpiece, best quality...）
- **character_base**: 从配置读取的人物特征
- **scene_part**: AI 根据用户要求生成的场景描述
- **mood_part**: AI 理解的情绪氛围

## 使用示例

**用户**: "发张你的自拍"

**AI 内部流程**:
1. 判断需要调用 `generate_selfie` Action
2. 分析场景：`scene_description: "indoor, casual setting"`
3. 分析姿势：`pose_or_action: "smiling, looking at viewer, peace sign"`
4. 生成提示词：`masterpiece, best quality, 1girl, long pink hair, blue eyes, elf ears, indoor, casual setting, smiling, looking at viewer, peace sign, happy, cheerful, beautiful lighting`
5. 加入队列等待执行（串行）
6. 生成图片并发送
7. 收到内部提醒 `[内部：已发送你的照片]`
8. AI 自然回复用户（例如："这是刚拍的~"或"怎么样？"）

## 权限管理
- **移除了手动权限检查**：不再在服务层检查 `allowed_groups`/`allowed_users`
- **使用权限装饰器**：通过框架的权限系统统一管理
- **配置项已删除**：`permissions.allowed_groups` 和 `permissions.allowed_users` 配置项已移除

## 任务队列监控
日志会显示：
- `全局生图任务队列处理器已启动（防429封号）`
- `任务已加入队列，当前队列长度: X`

建议监控队列长度，如果队列积压过多，说明请求频率过高。

## 配置示例
```toml
[main]
enable = true

[components]
action_enabled = true
command_enabled = true

[api]
api_keys = ["your_api_key_here"]
base_url = "https://image.idlecloud.cc/api"
cooldown = 20  # 串行队列+冷却时间双重保护

[generation]
model = "nai-diffusion-4-5-curated"
resolution = "1024x1024"
steps = 28
character_prompt = "1girl, beautiful detailed eyes, long pink hair, blue eyes, elf ears"  # 你的角色特征
```

## 注意事项
1. **冷却时间**：虽然有串行队列，但建议保留 `cooldown` 配置，双重保护
2. **character_prompt 重要性**：务必配置准确的角色特征，否则可能生成错误的人物
3. **Action 返回值**：返回 `None` 表示失败，返回 `[内部：...]` 是给 AI 的提示，不会发送给用户
