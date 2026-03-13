"""
AI 自拍生成 Action
当用户想看Bot的照片时调用，使用内置角色特征
"""
from typing import ClassVar

from src.common.logger import get_logger
from src.plugin_system.base.base_action import BaseAction, ChatMode

from .base_image_action import BaseImageAction

logger = get_logger("image_generator_plugin.selfie_action")


class GenerateSelfieAction(BaseImageAction):
    """
    AI 自拍生成 Action
    当用户想看Bot的照片/自拍/样子时调用
    """
    
    action_name = "generate_selfie"
    action_description = "生成【你自己】的照片发给用户。当用户想看你的照片、自拍、样子、外观时使用。配置文件中有你的角色特征锚定。"
    
    mode_enable = ChatMode.ALL
    parallel_action = False
    
    # Action 参数定义
    action_parameters: ClassVar[dict] = {
        "scene_description": {
            "type": "string",
            "description": "场景和氛围的NovelAI英文标签。必须是英文逗号分隔的标签，包括地点、时间、光线等元素。",
            "required": True
        },
        "pose_or_action": {
            "type": "string",
            "description": "姿势和动作的NovelAI英文标签。必须是英文逗号分隔的标签，描述肢体动作、表情、视线方向等。",
            "required": True
        },
        "mood": {
            "type": "string",
            "description": "情绪氛围的NovelAI英文标签。必须是英文逗号分隔的标签，描述情感状态和气氛。可选。",
            "required": False
        },
        "resolution": {
            "type": "string",
            "description": "图片画幅尺寸。竖图用'832x1216'（人物肖像）、横图用'1216x832'（风景/多人）、方图用'1024x1024'（头像特写）。",
            "required": True
        },
        "negative_prompt": {
            "type": "string",
            "description": "特殊场景的负面提示词，英文逗号分隔的标签。如无特殊需求可留空。",
            "required": False
        }
    }
    
    action_require: ClassVar[list] = [
        "**触发条件**：仅当用户想看【你】的照片/自拍/样子/外观时调用此Action。",
        "**角色锚定**：配置文件的character_prompt已定义你的角色特征，Action参数中**无需重复**描述你的基本外观（发型、眼睛颜色、经典服装等）。",
        "**绝对禁止中文**：所有参数必须100%使用英文NovelAI标签，不允许任何中文字符。",
        "**核心格式规则**：使用**逗号分隔的英文标签**。采用 NovelAI 标准格式（小写字母，下划线连接复合词）。标签顺序遵循权重递减：**质量/风格 > 动作/姿态 > 场景/光线**。",
        "**高级加权规则**：使用**冒号权重语法**精确控制标签重要性：`n::tag::`。n>1 为提升权重（例如 `1.3::winking::`），n<1 为降低权重。重点用于强调**动作、情绪和光影**。",
        "**标签转换原则**：将中文概念拆解为具体的英文标签。内容侧重描述**拍照场景（地点+时间+光线）**、**姿态（动作+表情+视线）**。注重描述性而非翻译。",
        "**分辨率选择**：根据拍照类型选择画幅 - 人物竖图832x1216，风景横图1216x832，头像方图1024x1024。",
        "**负面提示词**：必须根据内容需求填写negative_prompt。除了绝大部分情况都要添加的通用缺陷（如肢体扭曲、低分辨率）外，还要添加与当前场景或情绪冲突的元素，确保画质和自拍效果。",
        "**与draw_image区别**：draw_image是画【任意内容】，这个是画【你自己】。"
]

    async def execute(self, **kwargs) -> tuple[bool, str]:
        """
        执行 Action：生成AI照片并发送
        
        返回：
            (是否成功, 内部提醒词)
        """
        # 从 action_data 获取参数
        scene_description = self.action_data.get("scene_description", "")
        pose_or_action = self.action_data.get("pose_or_action", "")
        mood = self.action_data.get("mood", "")
        user_negative = self.action_data.get("negative_prompt", "")
        resolution = self.action_data.get("resolution", "832x1216")  # 自拍默认竖图
        
        # 获取服务
        service = self.get_service()
        if not service:
            return False, "图片生成服务不可用"
        
        # 解析画幅尺寸（失败时自动回退到竖图）
        width, height = self._parse_resolution(resolution, default="832x1216")
        
        # 构建完整提示词（AI已转换为英文标签）
        prompt = self._build_selfie_prompt(service, scene_description, pose_or_action, mood)
        logger.info(f"AI自拍生成 - 提示词: {prompt}, 画幅: {width}x{height}")
        
        # 记录负面提示词
        if user_negative:
            logger.info(f"用户负面提示词: {user_negative}")
        
        # 使用基类的统一方法生成并发送图片
        return await self.generate_and_send_image(
            prompt=prompt,            negative_prompt=user_negative,
            width=width,
            height=height,            success_message="[内部：已发送你的照片]",
            error_prefix="拍照失败"
        )
    
    def _build_selfie_prompt(
        self, 
        service, 
        scene_tags: str, 
        pose_tags: str, 
        mood_tags: str
    ) -> str:
        """
        构建自拍提示词
        
        Args:
            service: 图片生成服务（用于获取character_prompt配置）
            scene_tags: AI已转换为英文标签的场景描述
            pose_tags: AI已转换为英文标签的姿势动作
            mood_tags: AI已转换为英文标签的情绪氛围
            
        Returns:
            完整的提示词字符串
        """
        # 从配置获取人物特征（这是你的角色锚定）
        character_base = service.character_prompt
        if not character_base:
            character_base = "1girl, beautiful detailed eyes, long pink hair, blue eyes, elf ears"
        
        # 场景和动作
        scene_part = f"{scene_tags}, {pose_tags}" if scene_tags and pose_tags else ""
        
        # 情绪
        mood_part = f", {mood_tags}" if mood_tags else ""
        
        # 质量标签
        quality_tags = "masterpiece, best quality, ultra detailed, high resolution, illustration"
        
        # 组合完整提示词：质量 + 角色特征 + 场景动作 + 情绪 + 光效
        full_prompt = f"{quality_tags}, {character_base}, {scene_part}{mood_part}, beautiful lighting, depth of field"
        
        return full_prompt
