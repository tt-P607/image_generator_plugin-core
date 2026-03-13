# 图片生成插件优化说明 - 2025年12月15日

## 🎯 优化目标
让AI更主动地调用图片生成功能，明确两个Action的职责，改进提示词系统。

## ✅ 主要改进

### 1. **负面提示词系统升级**

#### 配置文件更新
```toml
[generation]
negative_prompt = "nsfw, nude, naked, r18, porn, sexual, explicit, adult content, bad anatomy, extra fingers, six fingers, mutated hands, poorly drawn hands, extra limbs, disfigured, malformed, missing fingers, extra digit, fewer digits, bad proportions, deformed, worst quality, low quality, normal quality, jpeg artifacts, signature, watermark, username, text, blurry"
```

**新增内容**：
- ✅ 禁止NSFW/R18内容
- ✅ 防止肢体扭曲（六指等常见问题）
- ✅ 保留原有的画质控制

**双层负面提示词机制**：
- **系统通用**：自动应用到所有生成（禁止nsfw + 防畸形）
- **AI特殊场景**：AI可以通过`negative_prompt`参数添加特定排除项
- **合并逻辑**：`最终负面词 = 系统通用 + AI添加`

### 2. **简化为两个核心Action**

#### ✅ DrawAction - 通用画图功能
**用途**：为用户画任何想要的图片

**触发场景**：
- "画个..."
- "生成一张..."
- "来张..."
- 任何想要图片的情况

**参数简化**：
```python
{
    "content_description": "用中文描述想要的图片",
    "negative_prompt": "特殊场景的排除项（可选）"
}
```

**关键改进**：
- ✅ 放宽触发条件，不要求"明确说画"
- ✅ 参数从3个简化为1个必填 + 1个可选
- ✅ 明确说明NovelAI格式和转换规则
- ✅ 提供大量转换示例

#### ✅ GenerateSelfieAction - Bot自拍功能
**用途**：生成Bot自己的照片

**触发场景**：
- "你的照片"
- "自拍"
- "看看你"
- "你长什么样"
- "你的样子"

**参数优化**：
```python
{
    "scene_description": "用中文描述场景",
    "pose_or_action": "用中文描述姿势",
    "mood": "用中文描述情绪（可选）",
    "negative_prompt": "排除项（可选）"
}
```

**关键特性**：
- ✅ 角色锚定：配置文件的`character_prompt`自动应用
- ✅ 明确区分：这是画"自己"，不是画"其他内容"
- ✅ 列出关键词让AI更容易识别

#### ❌ 移除 ImageGeneratorAction
- 功能与DrawAction重叠
- 参数要求英文标签，让AI困惑
- 简化为两个Action更清晰

### 3. **NovelAI提示词转换规则**

在每个Action的`action_require`中明确说明：

```python
action_require = [
    "✅ **NovelAI提示词格式**：你必须将中文描述转换为NovelAI风格的英文标签格式。",
    "✅ **标签格式示例**：",
    "   '可爱的粉发少女' → '1girl, pink hair, cute, kawaii'",
    "   '樱花树下' → 'cherry blossoms, under tree, petals'",
    "   '微笑' → 'smile, happy'",
    "✅ **必须包含画质标签**：总是在提示词开头加上 'masterpiece, best quality...'",
]
```

**好处**：
- AI知道这是NovelAI格式
- 提供具体转换示例
- 明确要求必须转换（不能直接用中文）

### 4. **更主动的调用策略**

#### DrawAction的调用建议：
```python
"✅ **主动调用**：当用户想要图片时，积极使用此功能，不要等待用户明确说'请画'。"
```

**改进前**：
```python
"仅当用户明确要求生成、绘制、画图片时才使用"  # ❌ 太严格
"不要在日常对话中主动建议"  # ❌ 过度限制
```

**改进后**：
- 移除"仅当明确要求"的限制
- 鼓励主动使用
- 提供多种触发场景

## 📊 对比总结

### Action数量
- **改进前**：3个Action（ImageGeneratorAction + DrawAction + SelfieAction）
- **改进后**：2个Action（DrawAction + SelfieAction）

### 参数复杂度
- **DrawAction改进前**：3个参数（subject + scene + style）
- **DrawAction改进后**：1个必填 + 1个可选（content_description + negative_prompt）

### 调用门槛
- **改进前**：要求"明确说画"，AI犹豫不敢调用
- **改进后**：放宽条件，鼓励主动调用

### 负面提示词
- **改进前**：单层，只有系统配置
- **改进后**：双层，系统通用 + AI特殊场景

## 🔧 技术实现细节

### 负面提示词合并逻辑
虽然当前代码中还未实现合并逻辑，但框架已准备好：

```python
# 在 image_service.py 的 generate_image 方法中
system_negative = self.negative_prompt  # 系统通用
user_negative = kwargs.get('user_negative_prompt', '')  # AI添加
combined = f"{system_negative}, {user_negative}" if user_negative else system_negative
```

### 提示词构建流程
```
用户中文描述 
  ↓ AI转换
英文标签 
  ↓ Action._build_prompt()
完整提示词 = 画质标签 + 内容标签 + 光效标签
```

## 📝 使用示例

### DrawAction 示例
```
用户："画个在樱花树下微笑的粉发少女"
↓
AI调用DrawAction:
{
  "content_description": "1girl, pink hair, smile, under cherry blossom tree, petals falling",
  "negative_prompt": ""
}
↓
最终提示词：
"masterpiece, best quality, ultra detailed, high resolution, illustration, 1girl, pink hair, smile, under cherry blossom tree, petals falling, beautiful lighting, depth of field"
```

### SelfieAction 示例
```
用户："发张你的自拍，在咖啡厅那种"
↓
AI调用GenerateSelfieAction:
{
  "scene_description": "cafe, afternoon, sunlight, indoor",
  "pose_or_action": "smile, looking at viewer, sitting",
  "mood": "happy, cheerful"
}
↓
最终提示词：
"masterpiece, best quality, ultra detailed, high resolution, illustration, 
1girl, beautiful detailed eyes, long pink hair, blue eyes, elf ears,  # ← 配置中的角色特征
cafe, afternoon, sunlight, indoor, smile, looking at viewer, sitting, happy, cheerful, 
beautiful lighting, depth of field"
```

## ⚠️ 注意事项

1. **character_prompt配置很重要**
   - 定义了Bot的外观特征
   - 只在SelfieAction中使用
   - 需要根据你的Bot形象定制

2. **AI必须理解NovelAI格式**
   - 系统提示词中应该提到这点
   - 或者在Action的description中强调

3. **负面提示词的合并**
   - 当前框架已准备好
   - 可能需要在image_service.py中完善合并逻辑

4. **测试建议**
   - 测试"画个..."是否触发DrawAction
   - 测试"你的照片"是否触发SelfieAction
   - 检查负面提示词是否生效（不应出现nsfw或六指）

## 🎉 预期效果

- ✅ AI更主动调用图片功能
- ✅ 两个Action职责清晰不混淆
- ✅ 提示词质量更好（有示例参考）
- ✅ 生成图片更安全（禁止nsfw + 防畸形）
- ✅ 特殊场景可以精细控制（AI添加负面词）
