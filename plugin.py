"""
NovelAI 图片生成插件 - 重构版
"""
from pathlib import Path
from typing import Any, ClassVar

from src.common.logger import get_logger
from src.plugin_system import BasePlugin, ComponentInfo, register_plugin, ConfigField
from src.plugin_system.base.component_types import PermissionNodeField

from .actions.selfie_action import GenerateSelfieAction
from .actions.draw_action import DrawAction
from .commands.image_command import ImageGeneratorCommand, ImageEditCommand, VibeManagementCommand
from .services.image_service import ImageGeneratorService

logger = get_logger("image_generator_plugin")


@register_plugin
class ImageGeneratorPlugin(BasePlugin):
    """
    NovelAI/IdleCloud 图片生成插件 - 重构版
    支持文生图、图生图、Vibe参考图等功能
    """

    plugin_name = "image_generator_plugin"
    plugin_description = "基于NovelAI/IdleCloud的AI图片生成插件"
    plugin_version = "2.0.0"
    plugin_author = "长安某 & 重构by AI"
    config_file_name = "config.toml"
    dependencies: ClassVar[list[str]] = []

    permission_nodes: ClassVar[list[PermissionNodeField]] = [
        PermissionNodeField(node_name="command.use", description="是否可以使用图片生成命令"),
    ]

    config_schema: ClassVar[dict] = {
        "plugin": {
            "enabled": ConfigField(type=bool, default=False, description="是否启用插件"),
        },
        "components": {
            "action_enabled": ConfigField(type=bool, default=True, description="是否启用 Action 组件"),
            "command_enabled": ConfigField(type=bool, default=True, description="是否启用 Command 组件"),
        },
        "api": {
            "api_keys": ConfigField(type=list, default=[], description="NovelAI API Keys列表（支持多个，会自动轮换）"),
            "username": ConfigField(type=str, default="", description="账号（用于Vibe编码和查询信息，可选）"),
            "password": ConfigField(type=str, default="", description="密码"),
            "base_url": ConfigField(type=str, default="https://image.novelai.net/ai/generate-image", description="API 基础URL"),
            "proxy": ConfigField(type=str, default="", description="代理地址（如 http://127.0.0.1:7890），留空则不使用代理"),
            "cooldown": ConfigField(type=int, default=20, description="请求冷却时间（秒）"),
        },
        "generation": {
            "model": ConfigField(type=str, default="nai-diffusion-4-5-curated", description="绘图模型"),
            "noise_schedule": ConfigField(type=str, default="karras", description="噪声调度"),
            "resolution": ConfigField(type=str, default="1024x1024", description="画布分辨率"),
            "steps": ConfigField(type=int, default=28, description="迭代步数"),
            "scale": ConfigField(type=float, default=5.0, description="引导比例"),
            "sampler": ConfigField(type=str, default="k_euler", description="采样器"),
            "prompt_guidance_rescale": ConfigField(type=float, default=0.0, description="提示词引导重新缩放比例"),
            "negative_prompt": ConfigField(
                type=str,
                default="nsfw, nude, naked, r18, porn, sexual, explicit, adult content, bad anatomy, extra fingers, six fingers, mutated hands, poorly drawn hands, extra limbs, disfigured, malformed, missing fingers, extra digit, fewer digits, bad proportions, deformed, worst quality, low quality, normal quality, jpeg artifacts, signature, watermark, username, text, blurry, logo, brand name, copyright name, artist name, fake watermark",
                description="通用负面提示词（禁止NSFW/R18内容，防止肢体扭曲如六指等，禁止logo和水印，AI会在此基础上添加特殊场景的负面词）"
            ),
            "character_prompt": ConfigField(
                type=str,
                default="1girl, beautiful detailed eyes, long pink hair, blue eyes, elf ears",
                description="AI自拍功能的角色特征锚定（用于生成Bot自己的照片，确保生成的是特定角色外观）"
            ),
        },
        "advanced": {
            "temp_dir": ConfigField(type=str, default="temp_images", description="临时图片保存目录（相对于插件目录）"),
            "vibe_storage_dir": ConfigField(type=str, default="vibes", description="Vibe素材存储目录（相对于插件目录）"),
            "max_vibes": ConfigField(type=int, default=4, description="最大Vibe叠加数量"),
            "img2img_default_strength": ConfigField(type=float, default=0.7, description="图生图默认强度"),
        },
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.image_service = None

    async def on_plugin_loaded(self):
        """
        插件加载完成后的回调，初始化服务
        """
        try:
            logger.info("初始化 ImageGeneratorPlugin...")
            
            # 创建并初始化服务实例
            self.image_service = ImageGeneratorService(self.get_config, Path(self.plugin_dir))
            logger.info("ImageGeneratorService 实例已创建")
            
            # 初始化服务（同时会设置单例）
            await self.image_service.initialize()
            logger.info("ImageGeneratorService 已初始化（单例模式）")
            
        except Exception as e:
            logger.error(f"ImageGeneratorPlugin 初始化失败: {e}", exc_info=True)
            raise

    def get_plugin_components(self) -> list[tuple[ComponentInfo, type]]:
        """
        返回插件包含的组件列表
        """
        components = []

        # 加载命令组件
        if self.get_config("components.command_enabled", True):
            components.append((ImageGeneratorCommand.get_plus_command_info(), ImageGeneratorCommand))
            components.append((ImageEditCommand.get_plus_command_info(), ImageEditCommand))
            components.append((VibeManagementCommand.get_plus_command_info(), VibeManagementCommand))

        # 加载动作组件
        if self.get_config("components.action_enabled", True):
            components.append((GenerateSelfieAction.get_action_info(), GenerateSelfieAction))
            components.append((DrawAction.get_action_info(), DrawAction))

        return components
