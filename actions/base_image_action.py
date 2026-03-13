"""
图片Action基类
为图片生成相关的Action提供通用功能
"""
from typing import Optional, Tuple

from src.common.logger import get_logger
from src.plugin_system.base.base_action import BaseAction

from ..services.image_service import ImageGeneratorService
from ..utils.image_utils import ImageUtils

logger = get_logger("image_generator_plugin.base_image_action")


class BaseImageAction(BaseAction):
    """
    图片Action基类
    封装图片生成和发送的通用逻辑
    """
    
    def get_service(self) -> Optional[ImageGeneratorService]:
        """获取图片生成服务实例"""
        service = ImageGeneratorService.get_instance()
        if not service:
            logger.error("无法获取图片生成服务")
        return service
    
    def get_user_info(self) -> Tuple[str, Optional[str]]:
        """
        获取用户和群组信息
        
        Returns:
            (用户ID, 群组ID或None)
        """
        # BaseAction 提供了 user_id 和 group_id 属性
        user_id = str(self.user_id) if hasattr(self, 'user_id') and self.user_id else ""
        group_id = str(self.group_id) if hasattr(self, 'group_id') and self.group_id else None
        return user_id, group_id
    
    async def generate_and_send_image(
        self, 
        prompt: str, 
        negative_prompt: Optional[str] = None,
        width: int = 1024,
        height: int = 1024,
        success_message: str = "[内部：已发送图片]",
        error_prefix: str = "生成失败"
    ) -> Tuple[bool, str]:
        """
        生成图片并发送（统一封装的方法）
        
        Args:
            prompt: 图片生成提示词
            negative_prompt: 负面提示词（可选）
            width: 图片宽度
            height: 图片高度
            success_message: 成功时返回的消息
            error_prefix: 错误消息前缀
            
        Returns:
            (是否成功, 消息)
        """
        # 获取服务
        service = self.get_service()
        if not service:
            return False, "图片生成服务不可用"
        
        # 获取用户信息
        user_id, group_id = self.get_user_info()
        
        # 生成图片
        logger.info(f"生成图片 - 提示词: {prompt}")
        try:
            success, msg, image_path = await service.generate_image(
                prompt=prompt,
                negative_prompt=negative_prompt,
                width=width,
                height=height,
                user_id=user_id,
                group_id=group_id
            )
            
            if success and image_path:
                # 读取并发送图片
                return await self.read_and_send_image(
                    image_path, 
                    success_message=success_message,
                    keep_file=True  # 保留文件用于调试
                )
            else:
                logger.error(f"图片生成失败: {msg}")
                return False, f"{error_prefix}: {msg}"
                
        except Exception as e:
            logger.error(f"生成图片异常: {e}", exc_info=True)
            return False, f"{error_prefix}: {e}"
    
    async def read_and_send_image(
        self, 
        image_path: str, 
        success_message: str = "[内部：已发送图片]",
        keep_file: bool = True
    ) -> Tuple[bool, str]:
        """
        读取图片文件并发送
        
        Args:
            image_path: 图片文件路径
            success_message: 成功时返回的消息
            keep_file: 是否保留临时文件
            
        Returns:
            (是否成功, 消息)
        """
        # 使用工具类读取图片
        success, msg, img_base64 = ImageUtils.read_image_as_base64(image_path)
        
        if not success or not img_base64:
            return False, msg
        
        # 发送图片
        try:
            await self.send_image(img_base64)
            logger.info("图片已发送")
            
            # 保留临时文件供后续查看
            ImageUtils.cleanup_temp_file(image_path, keep_file=True)
            
            return True, success_message
            
        except Exception as e:
            logger.error(f"发送图片失败: {e}", exc_info=True)
            return False, f"发送图片失败: {e}"
    
    def _parse_resolution(self, resolution: str, default: str = "1024x1024") -> tuple[int, int]:
        """
        解析画幅字符串为宽高，失败时自动回退到默认值
        
        Args:
            resolution: 画幅字符串，如 '1216x832' 或 '832x1216' 或 '1024x1024'
            default: 默认画幅（当解析失败或尺寸不支持时使用）
            
        Returns:
            (width, height)
        """
        try:
            width_str, height_str = resolution.lower().split('x')
            width = int(width_str.strip())
            height = int(height_str.strip())
            
            # 验证尺寸是否在允许范围内
            valid_sizes = [(1216, 832), (832, 1216), (1024, 1024)]
            if (width, height) not in valid_sizes:
                logger.warning(f"不支持的画幅 {width}x{height}，使用默认 {default}")
                # 递归解析默认值
                return self._parse_resolution(default, default="1024x1024")
            
            return width, height
        except Exception as e:
            logger.error(f"解析画幅失败: {resolution}, 错误: {e}, 使用默认 {default}")
            # 尝试解析默认值，如果默认值也解析失败，直接返回1024x1024
            if default != "1024x1024":
                return self._parse_resolution(default, default="1024x1024")
            return 1024, 1024
