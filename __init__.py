from src.plugin_system.base.plugin_metadata import PluginMetadata

__plugin_meta__ = PluginMetadata(
    name="NovelAI 图片生成插件",
    description="基于 NovelAI/IdleCloud 的AI图片生成插件，支持文生图、图生图以及 Vibe 参考图功能。",
    usage="使用 /nai_image 命令生成图片，使用 /nai_edit 命令编辑图片",
    version="2.0.0",
    author="长安某 & 重构by AI",
    license="AGPL-v3.0",
    repository_url="https://github.com/your-repo/image_generator_plugin",
    keywords=["ai", "图片生成", "novelai", "文生图", "图生图", "vibe"],
    categories=["Utility", "AI", "Image Generation"],
    extra={
        "is_built_in": False,
        "plugin_type": "tools",
    },
    python_dependencies=["aiohttp", "Pillow"]
)
