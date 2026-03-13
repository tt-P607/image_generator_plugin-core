"""AI画图 Action - 为用户生成任何图片"""
from typing import ClassVar

from src.common.logger import get_logger
from src.plugin_system.base.base_action import ChatMode

from .base_image_action import BaseImageAction

logger = get_logger("image_generator_plugin.draw_action")


class DrawAction(BaseImageAction):
    """AI画图动作 - 为用户画任何想要的图片"""
    
    action_name = "draw_image"
    action_description = "为用户画一张图片。当用户想要任何图片时就使用此功能，包括但不限于：'画个...' '生成一张...' '来张...' 等。"
    
    mode_enable = ChatMode.ALL
    parallel_action = False
    
    # Action 参数定义
    action_parameters: ClassVar[dict] = {
        "content_description": {
            "type": "string",
            "description": "图片内容的NovelAI英文标签。必须是英文逗号分隔的标签，详细描述主体、场景、动作、氛围、光线等所有视觉元素。",
            "required": True
        },
        "resolution": {
            "type": "string",
            "description": "图片画幅尺寸。横图用'1216x832'，竖图用'832x1216'，方图用'1024x1024'。根据内容主体形态选择。",
            "required": True
        },
        "negative_prompt": {
            "type": "string",
            "description": "特殊场景的负面提示词，英文逗号分隔的标签，用于排除不想要的元素。如无特殊需求可留空。",
            "required": False
        }
    }
    
    action_require: ClassVar[list] = [
        "**主动调用**：当用户想要图片时，积极使用此功能，不要等待用户明确说'请画'。",
        "**绝对禁止中文**：content_description必须100%使用英文NovelAI标签，不允许任何中文字符。",
        "**核心格式规则**：使用**逗号分隔的英文标签**。采用 NovelAI 标准格式（小写字母，下划线连接复合词）。标签顺序遵循权重递减：**质量/风格 > 主体/动作 > 细节/环境**。",
        "**高级加权规则**：使用**冒号权重语法**精确控制标签重要性：`n::tag::`。n>1 为提升权重（例如 `1.3::red hair::`），n<1 为降低权重。",
        "**标签转换原则**：将中文概念拆解为具体的英文标签。人物描述需包含**数量(1girl/2girls)+特征+服装+表情+动作**。场景描述需包含**地点+时间+光线+氛围**。针对用户强调的元素必须进行加权。",
        "**角色标注规则**：特定角色必须标注来源，格式为 `character_name (source)` (例如：`hutao (genshin impact)`）。如果需指定**皮肤或特殊服装**，使用 `character_name_(skin_tag)_(source)` 格式。",
        "**画质标签**：在内容描述中，可包含`masterpiece, best quality, highres`等画质标签以确保图像质量。",
        "**分辨率选择**：根据内容主体形态选择画幅 - 人物竖图832x1216，风景横图1216x832，方形构图1024x1024。",
        "**负面提示词**：必须根据内容需求填写negative_prompt。除了绝大部分情况都要添加的通用缺陷（如肢体扭曲、低分辨率）外，应添加与当前主题冲突或不想要的元素。"
]

    
    async def execute(self, **kwargs) -> tuple[bool, str]:
        """执行画图动作"""
        # 从 action_data 获取参数
        content_description = self.action_data.get("content_description", "")
        user_negative = self.action_data.get("negative_prompt", "")
        resolution = self.action_data.get("resolution", "1024x1024")
        
        if not content_description:
            logger.warning("画图动作未提供内容描述")
            return False, "画什么呢？请告诉我你想要的图片内容~"
        
        # 解析画幅尺寸（失败时自动回退到方形画布）
        width, height = self._parse_resolution(resolution, default="1024x1024")
        
        # 构建完整提示词（content_description已经是AI转换后的英文标签）
        prompt = self._build_prompt(content_description)
        logger.info(f"AI画图 - 提示词: {prompt}, 画幅: {width}x{height}")
        
        # 记录负面提示词（服务层会自动合并系统通用 + AI特殊场景）
        if user_negative:
            logger.info(f"用户负面提示词: {user_negative}")
        
        # 使用基类的统一方法生成并发送图片
        return await self.generate_and_send_image(
            prompt=prompt,
            negative_prompt=user_negative,
            width=width,
            height=height,
            success_message="[内部：已发送画作]",
            error_prefix="画画失败了"
        )
    
    def _build_prompt(self, content_tags: str) -> str:
        """
        构建图片生成提示词
        
        Args:
            content_tags: AI已转换为英文标签的内容描述
            
        Returns:
            完整的提示词字符串
        """
        # 画质标签
        quality_tags = "masterpiece, best quality, ultra detailed, high resolution, illustration"
        
        # 组合完整提示词
        full_prompt = f"{quality_tags}, {content_tags}, beautiful lighting, depth of field"
        
        return full_prompt

