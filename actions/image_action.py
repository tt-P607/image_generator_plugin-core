"""
图片生成 Action
供 AI 调用的图片生成接口
"""
from typing import ClassVar, Optional

from src.common.logger import get_logger
from src.plugin_system.base.base_action import BaseAction, ChatMode

from .base_image_action import BaseImageAction

logger = get_logger("image_generator_plugin.action")


class ImageGeneratorAction(BaseImageAction):
    """
    AI 图片生成动作
    允许 AI 根据对话内容自动调用图片生成功能
    """

    action_name = "generate_image"
    action_description = "根据用户的描述生成AI图片(NovelAI风格)。仅当用户明确要求生成图片时使用。"

    mode_enable = ChatMode.ALL
    parallel_action = False

    action_parameters: ClassVar[dict] = {
        "prompt": {
            "type": "string",
            "description": (
                "图片生成的提示词，必须是英文标签格式。"
                "格式要求：使用英文逗号分隔的标签，例如: 'masterpiece, best quality, 1girl, long hair, blue eyes'"
                "必须包含画质标签，如: masterpiece, best quality, high resolution"
            ),
            "required": True
        },
        "is_edit_mode": {
            "type": "boolean",
            "description": (
                "是否为图生图模式。当用户发送了图片并要求修改/编辑时设为 true，否则为 false。"
            ),
            "required": False
        },
        "edit_strength": {
            "type": "number",
            "description": (
                "图生图的重绘强度，范围 0.1-0.99。"
                "微调细节(添加配饰等): 0.4-0.6; "
                "修改颜色/发型/背景: 0.75-0.9; "
                "完全改变: 0.99。"
                "仅在 is_edit_mode=true 时有效。"
            ),
            "required": False
        }
    }

    action_require: ClassVar[list] = [
        "仅当用户明确要求生成、绘制、画图片时才使用此动作。",
        "提示词(prompt)必须是英文标签格式，不能是中文或完整句子。",
        "始终在提示词开头添加画质标签: 'masterpiece, best quality'",
        "如果用户用中文描述，你需要将其转换为英文标签格式。例如: '一个长发女孩' -> '1girl, long hair'",
        "图生图模式(is_edit_mode=true)仅在用户发送了图片并要求修改时使用。",
        "不要在日常对话中主动建议使用此功能，除非用户明确表达了生成图片的意图。"
    ]

    async def execute(self, **kwargs) -> tuple[bool, str]:
        """
        执行图片生成动作
        
        Returns:
            (是否成功, 消息)
        """
        try:
            # 从 action_data 获取参数
            prompt = self.action_data.get("prompt", "")
            is_edit_mode = self.action_data.get("is_edit_mode", False)
            edit_strength = self.action_data.get("edit_strength")
            
            # 获取服务
            service = self.get_service()
            if not service:
                return False, "图片生成服务未初始化"

            # 获取用户信息
            user_id, group_id = self.get_user_info()

            # 验证提示词
            if not prompt or len(prompt.strip()) == 0:
                return False, "提示词不能为空"

            # 确保提示词包含画质标签
            prompt = self._ensure_quality_tags(prompt)

            # 图生图模式
            img_base64 = None
            if is_edit_mode:
                img_base64 = await self._extract_image_from_context()
                if not img_base64:
                    return False, "图生图模式需要引用图片，但未找到图片"

            # 发送生成中的提示
            mode_text = "编辑图片" if is_edit_mode else "生成图片"
            await self.send_text(f"🎨 正在{mode_text}，请稍候...")

            # 调用服务生成图片
            success, message, image_path = await service.generate_image(
                prompt=prompt,
                user_id=user_id,
                group_id=group_id,
                is_img2img=is_edit_mode,
                img_base64=img_base64,
                strength=edit_strength
            )

            if success and image_path:
                # 使用基类方法发送图片
                send_success, send_msg = await self.read_and_send_image(
                    image_path,
                    success_message=f"图片{mode_text}成功",
                    keep_file=False  # 命令方式生成的图片可以清理
                )
                return send_success, send_msg
            else:
                return False, message

        except Exception as e:
            logger.error(f"执行图片生成动作失败: {e}", exc_info=True)
            return False, f"生成失败: {str(e)}"
    
    def _ensure_quality_tags(self, prompt: str) -> str:
        """确保提示词包含画质标签"""
        if "masterpiece" not in prompt.lower() and "best quality" not in prompt.lower():
            return f"masterpiece, best quality, {prompt}"
        return prompt

    async def _extract_image_from_context(self) -> Optional[str]:
        """从上下文中提取图片的base64编码"""
        # TODO: 实现从消息中提取图片的功能
        # 需要根据框架实际的消息结构来实现
        logger.warning("图生图功能暂未实现，需要框架支持获取消息中的图片")
        return None
