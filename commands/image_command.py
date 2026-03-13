
"""
图片生成命令
"""
import random
from typing import ClassVar, Dict, List, Optional

from src.common.logger import get_logger
from src.plugin_system.base.command_args import CommandArgs
from src.plugin_system.base.plus_command import PlusCommand
from src.plugin_system.utils.permission_decorators import require_permission

from ..services.image_service import ImageGeneratorService
from ..utils.image_utils import ImageUtils

logger = get_logger("image_generator_plugin.command")


# ============ 随机回复模板（防风控）- 爱莉希雅风格 ============
# 角色特点：活泼热情、俏皮可爱、若即若离的优雅、喜欢捉弄和撒娇的时尚少女

# 记录上次使用的模板索引，避免连续重复
_last_used: Dict[str, int] = {}


def pick(templates: List[str], key: str = "") -> str:
    """从模板列表中随机选择一个，避免与上次相同"""
    if not templates:
        return ""
    if len(templates) == 1:
        return templates[0]
    
    # 获取上次使用的索引
    last_idx = _last_used.get(key, -1)
    
    # 生成不重复的随机索引
    available = [i for i in range(len(templates)) if i != last_idx]
    new_idx = random.choice(available)
    
    # 记录本次使用的索引
    if key:
        _last_used[key] = new_idx
    
    return templates[new_idx]


def humanize_error(error: str) -> str:
    """将技术性错误信息转换为自然语言"""
    error_str = str(error).lower()
    
    # 常见HTTP错误码转换
    if "429" in error_str or "too many" in error_str or "rate limit" in error_str:
        return "请求太频繁了，服务器让我歇一会儿呢"
    elif "443" in error_str or "ssl" in error_str or "certificate" in error_str:
        return "网络连接有点问题，可能是代理或者证书的事"
    elif "503" in error_str or "service unavailable" in error_str:
        return "服务器那边在维护呢，等会儿再试试吧"
    elif "502" in error_str or "bad gateway" in error_str:
        return "服务器那边出了点小状况，稍后再试试"
    elif "500" in error_str or "internal server" in error_str:
        return "服务器内部出了点问题，不是我的锅哦"
    elif "404" in error_str or "not found" in error_str:
        return "找不到资源呢，可能链接有问题"
    elif "401" in error_str or "unauthorized" in error_str:
        return "认证失败了，可能是API密钥的问题"
    elif "403" in error_str or "forbidden" in error_str:
        return "没有权限访问呢，被拒绝了"
    elif "timeout" in error_str or "timed out" in error_str:
        return "等太久了，网络超时了呢"
    elif "connection" in error_str or "connect" in error_str:
        return "网络连接出了问题，检查一下网络吧"
    elif "proxy" in error_str:
        return "代理那边好像有问题"
    elif "未初始化" in error_str or "not initialized" in error_str:
        return "服务还没准备好呢，稍等一下"
    else:
        # 如果是未知错误，简化显示
        if len(error_str) > 50:
            return "遇到了一些技术问题，稍后再试试吧"
        return str(error)


# =============== 缺少提示词时的提示 ===============
MISSING_PROMPT_HINTS = [
    "呐呐，想让我画什么呀？比如：*画图 横图 sunset, mountains",
    "诶，你还没告诉我要画什么呢，用法是：*画图 <提示词>",
    "画什么好呢？快告诉我嘛，比如：*画图 风景 starry night",
    "嗯？光是喊我画图可不行哦，给个提示词吧",
    "哈？就这样让我画？说说要画什么嘛",
    "呵呵，你是想考验我的读心术吗？告诉我想画什么",
    "诶诶诶，提示词呢提示词，不说我可不知道画什么",
    "想让我画画？那得先告诉我画什么呀",
    "嘿，你忘了最重要的东西哦，画什么呀？",
    "唔...你是想让我猜吗？还是快告诉我想画什么吧",
    "哎呀，提示词呢？不给提示词我怎么知道画什么",
    "等等等等，你还没说要画什么呢",
    "呐，就这么空着手来找我画画？说说要画什么嘛",
    "欸？你是在逗我玩吗？快告诉我想画什么",
    "哼，不给提示词就想让我画画？没门",
    "亲爱的，画什么呢？快快告诉我吧",
]

# =============== 画幅不支持时的提示 ===============
UNSUPPORTED_SIZE_HINTS = [
    "唔，{size}这个尺寸人家画不了呢，试试：方图/横图/竖图",
    "诶？{size}这个画幅有点奇怪哦，可以用：方图、横图、竖图",
    "呜，{size}暂时不支持呢，换一个吧，支持：方/横/竖",
    "{size}？这个尺寸我不太会呢，试试方图或横图或竖图？",
    "哎呀，{size}超出我的能力范围了呢，来个方图/横图/竖图吧",
    "嗯...{size}这个尺寸有点为难我了，换成方图/横图/竖图试试？",
    "不好意思呀，{size}我画不来呢，支持的有：方图、横图、竖图",
    "唔唔，{size}这个规格有点奇怪呢，要不换个方/横/竖？",
    "诶诶，{size}这个画不了呢，试试：方图/横图/竖图",
    "呃，{size}没法画呢，换一个吧，可选：方图/横图/竖图",
    "哈？{size}？这个尺寸我真不会呢，来个正常的吧：方/横/竖",
    "嗯嗯嗯，{size}不太行呢，支持的画幅有：方图/横图/竖图",
    "抱歉啦，{size}这个规格超纲了，换成方图/横图/竖图吧",
    "啊这，{size}画不了呢，试试看：方图、横图、竖图？",
    "呐呐，{size}这个不行哦，可以用的有：方图/横图/竖图",
]

# =============== 有画幅但缺少提示词 ===============
SIZE_NO_PROMPT_HINTS = [
    "诶，画幅选好了，但是...画什么呀？",
    "嗯嗯，画布准备好了，那...画什么呢？",
    "好嘞，尺寸OK，但是提示词呢？",
    "画幅收到，不过...你还没说画什么呢",
    "唔，尺寸定好了，接下来告诉我画什么吧",
    "哈哈，画布有了，就差告诉我画什么了",
    "收到画幅，但是呢...提示词在哪里？",
    "好的好的，尺寸OK，那么...画什么好呢？",
    "嗯，画幅确认，接下来该告诉我内容了吧",
    "诶诶，尺寸选好了哦，画什么呀画什么呀？",
    "画布准备完毕，就差一个提示词啦",
    "唔唔，尺寸有了，那...要画点什么呢？",
    "好嘞好嘞，画幅收到，现在告诉我画什么",
    "嗯哼，尺寸OK，但你还没说要画什么呢",
    "哎呀，画布选好了，提示词呢提示词",
]

# =============== 开始绘图的提示 ===============
START_DRAWING_HINTS = {
    "方形": [
        "好哒，方形画布准备好啦，开始作画",
        "方形构图，交给我吧，马上开始",
        "正方形画布就绪，让我来施展一下",
        "好的，方图马上来，稍等一下哦",
        "方形画布准备完毕，开始画画啦",
        "嗯嗯，方图收到，正在认真作画中",
        "方形，我最喜欢的构图之一呢，开始咯",
        "好嘞，方图马上就来，等我一下",
        "方形画布get，开始创作啦",
        "收到收到，方图开始，请稍候",
        "方形构图确认，让我来画画看",
        "好的好的，方图正在路上，稍等片刻",
        "嘿嘿，方形画布已就位，开始施法",
        "方图任务接收，认真作画中...",
        "好哒好哒，方形画布启动，开画",
    ],
    "横向": [
        "好哒，横向画布准备好啦，开始作画",
        "横构图，很适合风景呢，开始画",
        "宽屏画布就绪，让我来施展一下",
        "横图模式启动，马上开始哦",
        "横向画布准备完毕，作画中",
        "嗯嗯，横图收到，这个构图我喜欢",
        "横幅画布get，开始创作啦",
        "好嘞，横图马上就来，稍等一下",
        "横向宽画布就位，开始画画",
        "收到收到，横图开始，请期待",
        "横构图确认，让我来大展身手",
        "好的好的，横图正在路上，等一等",
        "嘿嘿，横向画布已准备，开始咯",
        "横图任务接收，努力作画中...",
        "好哒好哒，宽屏画布启动，开画",
    ],
    "竖向": [
        "好哒，竖向画布准备好啦，开始作画",
        "竖构图，很适合人物呢，开始画",
        "长画布就绪，让我来施展一下",
        "竖图模式启动，马上开始哦",
        "竖向画布准备完毕，作画中",
        "嗯嗯，竖图收到，人像最佳构图呢",
        "竖幅画布get，开始创作啦",
        "好嘞，竖图马上就来，稍等一下",
        "竖向长画布就位，开始画画",
        "收到收到，竖图开始，请期待",
        "竖构图确认，让我来好好画",
        "好的好的，竖图正在路上，等一等",
        "嘿嘿，竖向画布已准备，开始咯",
        "竖图任务接收，认真作画中...",
        "好哒好哒，长画布启动，开画",
    ],
}

# =============== 绘图成功后的提示 ===============
DRAW_SUCCESS_HINTS = [
    "锵锵，画好啦，怎么样怎么样？",
    "完成，看看效果如何，满意吗？",
    "画好了，希望你会喜欢哦",
    "噔噔噔噔，作品出炉啦",
    "搞定，这就是你要的图，喜欢吗？",
    "好啦好啦，画完了，快看快看",
    "呐，画好了哦，还满意吗？",
    "嘿嘿，完成啦，怎么样怎么样？",
    "成品来咯，看看我画得如何",
    "画完啦画完啦，喜欢的话就好",
    "噔，这就是你想要的，满意吗？",
    "大功告成，看看效果吧",
    "哒哒，图来咯，喜欢吗喜欢吗？",
    "完成完成，怎么样，还不错吧？",
    "呐呐，画好了，希望你满意",
    "诶嘿，搞定，看看这个",
]

# =============== 图生图缺少提示词 ===============
EDIT_MISSING_PROMPT_HINTS = [
    "呐，想改图的话，先引用一张图片然后告诉我怎么改，例如：*改图 blue background 0.7",
    "诶？要图生图的话，需要引用图片和提示词哦，用法：*改图 <提示词> [强度]",
    "唔，告诉我要怎么改这张图呀？比如：*改图 white cat 0.6",
    "改图的话，先引用图片再告诉我想怎么改",
    "嗯？要改什么呢？先引用图片再说说看",
    "诶诶，改图需要图片和提示词哦，先引用一张",
    "想让我改图呀？先引用图片然后告诉我怎么改",
    "唔唔，改图的话需要两个东西：图片和提示词",
    "呐呐，要改图先引用一张，然后告诉我改成什么",
    "改图任务收到，但是...图片和提示词呢？",
    "诶，改图需要引用图片的哦，不然我不知道改什么",
    "嗯嗯，想改图呀？先发个图片引用给我看看",
    "要图生图的话，先引用图片然后说说想怎么改",
    "唔，改图需要原图呢，先引用一张图片吧",
    "哈？改什么图呀？先给我看看原图嘛",
]

# =============== 未找到引用图片 ===============
NO_REFERENCE_IMAGE_HINTS = [
    "诶？我需要一张图片才能帮你修改呀，记得引用图片哦",
    "唔...没看到图片呢，要先引用一张图片",
    "图片呢图片呢？先引用一张图再来改吧",
    "欸？没有图片我改不了呀，先引用一张图片吧",
    "呐呐，图片在哪里？先引用一张再来找我",
    "诶诶诶，图呢？要改图先给我看原图呀",
    "唔唔，没有原图怎么改呢？引用一张过来",
    "嗯？图片没看到呢，先引用一张图片吧",
    "哈？图在哪？先引用一张图片我才能帮你改呀",
    "诶呀，图片呢？要改图的话得先引用原图哦",
    "没有图片我怎么改嘛，先引用一张过来",
    "唔...原图呢？引用一张图片我来帮你改",
    "呐，要改图得有图才行呀，先引用一张吧",
    "图呢图呢？先引用图片再来找我改图",
    "诶？没看到引用的图呢，发一张给我看看",
]

# =============== 开始图生图 ===============
START_EDITING_HINTS = [
    "好，让我来调整一下这张图{strength}",
    "收到，开始修改图片{strength}",
    "OK，图片编辑中{strength}，稍等哦",
    "好的，正在处理图片{strength}，请期待",
    "嗯嗯，开始改图咯{strength}",
    "交给我吧，正在修改中{strength}",
    "好嘞，图片处理开始{strength}",
    "收到收到，改图中{strength}，请稍候",
    "嘿嘿，开始施法改图{strength}",
    "好哒，图片编辑启动{strength}",
    "唔唔，开始修改啦{strength}，等我一下",
    "OK OK，处理中{strength}，很快就好",
    "诶嘿，改图任务开始{strength}",
    "好的好的，正在编辑{strength}",
    "收到，图片魔法启动{strength}",
]

# =============== 图生图成功 ===============
EDIT_SUCCESS_HINTS = [
    "锵锵，图片改好啦，怎么样？",
    "改好啦，看看效果如何",
    "完成，这样可以吗？满意吗？",
    "搞定，修改后的图来咯",
    "噔噔，改好了，看看怎么样？",
    "好啦好啦，图片编辑完成",
    "呐，改好了哦，还满意吗？",
    "嘿嘿，完成啦，效果如何？",
    "修改完毕，看看这个",
    "改完啦改完啦，喜欢吗？",
    "噔，图片来咯，满意吗？",
    "大功告成，看看效果吧",
    "哒哒，改好了，怎么样怎么样？",
    "完成完成，这样可以吗？",
    "呐呐，图片改好啦，喜欢吗",
]

# =============== 通用错误提示 ===============
ERROR_HINTS = [
    "诶呀，出问题了，{error}",
    "唔...出错了呢，{error}",
    "不好意思呀，出了点问题，{error}",
    "呜呜，发生错误了，{error}",
    "啊这...出问题了，{error}",
    "诶诶诶，报错了，{error}",
    "唔唔，好像哪里不对，{error}",
    "抱歉抱歉，出错了，{error}",
    "呃...发生了一点小问题，{error}",
    "哎呀哎呀，出问题了，{error}",
    "嗯...好像出错了呢，{error}",
    "呜...不好意思出问题了，{error}",
    "诶？出错了，{error}",
    "唔...这边有点问题，{error}",
    "啊...不好意思呢，出错了，{error}",
]

# =============== 生成失败提示 ===============
GENERATE_ERROR_HINTS = [
    "呜呜，生成失败了，{error}",
    "诶呀，图片没画出来，{error}",
    "不好意思，出了点问题，{error}",
    "唔...生成出错了呢，{error}",
    "抱歉抱歉，失败了，{error}",
    "呃...画不出来呢，{error}",
    "哎呀，生成失败了，{error}",
    "呜...没能画出来，{error}",
    "诶诶，出问题了，{error}",
    "唔唔，生成遇到错误，{error}",
    "不好意思呀，失败了，{error}",
    "啊...画失败了呢，{error}",
    "呜呜呜，出错了，{error}",
    "诶？生成失败了，{error}",
    "唔...抱歉没画成功，{error}",
]


class ImageGeneratorCommand(PlusCommand):
    """
    图片生成命令集合
    支持文生图、图生图、Vibe管理等功能
    """

    command_name: str = "nai_image"
    command_description: str = "NovelAI 文生图 - 根据提示词生成图片"
    command_aliases: ClassVar[list[str]] = ["画图", "文生图", "生成图片", "画"]
    command_usage = """
画图命令用法：
  *画图 <提示词>                      - 方图(1024x1024)
  *画图 横图 <提示词>                  - 横图(1216x832)
  *画图 竖图 <提示词>                  - 竖图(832x1216)
  *画图 <提示词> ---<负面词>           - 自定义负面提示词
  
快捷预设：
  *画图 人物 [描述]                    - 竖图+人物预设
  *画图 风景 [描述]                    - 横图+风景预设
"""

    # 画幅别名映射
    SIZE_ALIASES = {
        "方": (1024, 1024),
        "方图": (1024, 1024),
        "square": (1024, 1024),
        "横": (1216, 832),
        "横图": (1216, 832),
        "横版": (1216, 832),
        "landscape": (1216, 832),
        "竖": (832, 1216),
        "竖图": (832, 1216),
        "竖版": (832, 1216),
        "portrait": (832, 1216),
    }
    
    # 预设模板
    PRESETS = {
        "人物": {
            "size": (832, 1216),
            "prefix": "masterpiece, best quality, 1girl, ",
            "suffix": ", detailed, beautiful"
        },
        "风景": {
            "size": (1216, 832),
            "prefix": "masterpiece, landscape, scenery, ",
            "suffix": ", detailed, high resolution"
        },
        "头像": {
            "size": (1024, 1024),
            "prefix": "masterpiece, portrait, close-up, ",
            "suffix": ", detailed face, high quality"
        },
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    @require_permission("plugin.image_generator_plugin.command.use")
    async def execute(self, args: CommandArgs) -> tuple[bool, str, bool]:
        """
        执行文生图命令
        """
        all_args = args.get_args()
        if not all_args:
            await self.send_text(pick(MISSING_PROMPT_HINTS, "missing_prompt"))
            return False, "缺少提示词参数", True

        # 默认值
        width, height = 1024, 1024
        prompt_start_idx = 0
        preset_prefix = ""
        preset_suffix = ""
        
        first_arg = all_args[0].lower()
        
        # 1. 检查预设
        if first_arg in self.PRESETS:
            preset = self.PRESETS[first_arg]
            width, height = preset["size"]
            preset_prefix = preset["prefix"]
            preset_suffix = preset["suffix"]
            prompt_start_idx = 1
            logger.info(f"使用预设: {first_arg}")
        
        # 2. 检查画幅别名
        elif first_arg in self.SIZE_ALIASES:
            width, height = self.SIZE_ALIASES[first_arg]
            prompt_start_idx = 1
            logger.info(f"使用画幅别名: {first_arg} -> {width}x{height}")
        
        # 3. 检查传统画幅格式 (1024x1024)
        else:
            normalized_arg = all_args[0].replace('×', 'x').replace('*', 'x').replace('X', 'x')
            if 'x' in normalized_arg.lower():
                try:
                    w_str, h_str = normalized_arg.lower().split('x')
                    w, h = int(w_str.strip()), int(h_str.strip())
                    if (w, h) in [(1216, 832), (832, 1216), (1024, 1024)]:
                        width, height = w, h
                        prompt_start_idx = 1
                    else:
                        await self.send_text(pick(UNSUPPORTED_SIZE_HINTS, "unsupported_size").format(size=f"{w}x{h}"))
                        return False, "画幅不支持", True
                except:
                    pass
        
        # 提取提示词
        prompt_raw = " ".join(all_args[prompt_start_idx:])
        if not prompt_raw.strip():
            await self.send_text(pick(SIZE_NO_PROMPT_HINTS, "size_no_prompt"))
            return False, "缺少提示词", True

        # 解析正负面提示词
        if "---" in prompt_raw:
            parts = prompt_raw.split("---", 1)
            prompt = parts[0].strip()
            negative_prompt = parts[1].strip() if len(parts) > 1 else None
        else:
            prompt = prompt_raw.strip()
            negative_prompt = None
        
        # 应用预设
        if preset_prefix or preset_suffix:
            prompt = f"{preset_prefix}{prompt}{preset_suffix}".strip()

        try:
            image_service = ImageGeneratorService.get_instance()
            if not image_service:
                raise RuntimeError("ImageGeneratorService 未初始化")

            user_id = str(self.message.user_info.user_id)
            group_id = str(self.message.group_info.group_id) if self.message.group_info else None

            size_hints = {(1024, 1024): "方形", (1216, 832): "横向", (832, 1216): "竖向"}
            size_hint = size_hints.get((width, height), "方形")
            await self.send_text(pick(START_DRAWING_HINTS.get(size_hint, START_DRAWING_HINTS["方形"]), f"start_drawing_{size_hint}"))
            
            success, message, image_path = await image_service.generate_image(
                prompt=prompt,
                negative_prompt=negative_prompt,
                user_id=user_id,
                group_id=group_id,
                width=width,
                height=height,
                is_img2img=False,
                from_command=True  # 命令调用，保存到command_images
            )

            if success and image_path:
                # 使用工具类读取并发送图片
                success_read, msg, img_b64 = ImageUtils.read_image_as_base64(image_path)
                if success_read and img_b64:
                    await self.send_image(img_b64)
                    await self.send_text(pick(DRAW_SUCCESS_HINTS, "draw_success"))
                    # 保留临时文件用于调试
                    ImageUtils.cleanup_temp_file(image_path, keep_file=True)
                    return True, "图片生成成功", True
                else:
                    await self.send_text(pick(ERROR_HINTS, "error").format(error=humanize_error(msg)))
                    return False, msg, True
            else:
                await self.send_text(pick(GENERATE_ERROR_HINTS, "generate_error").format(error=humanize_error(message)))
                return False, message, True

        except Exception as e:
            logger.error(f"执行 /nai_image 命令时出错: {e}", exc_info=True)
            await self.send_text(pick(GENERATE_ERROR_HINTS, "generate_error").format(error=humanize_error(str(e))))
            return False, "命令执行异常", True


class ImageEditCommand(PlusCommand):
    """
    图生图命令 - 基于引用图片进行编辑
    """

    command_name: str = "nai_edit"
    command_description: str = "NovelAI 图生图 - 基于引用图片进行编辑"
    command_aliases: ClassVar[list[str]] = ["改图", "图生图"]
    command_usage = "/nai_edit <英文提示词> [强度:0.1-0.99]"

    @require_permission("plugin.image_generator_plugin.command.use")
    async def execute(self, args: CommandArgs) -> tuple[bool, str, bool]:
        """
        执行图生图命令
        """
        all_args = args.get_args()
        if not all_args:
            await self.send_text(pick(EDIT_MISSING_PROMPT_HINTS, "edit_missing_prompt"))
            return False, "缺少提示词参数", True

        # 解析参数
        prompt, strength = self._parse_args(all_args)

        try:
            # 获取服务
            image_service = ImageGeneratorService.get_instance()
            if not image_service:
                raise RuntimeError("ImageGeneratorService 未初始化")

            # 获取引用的图片
            image_b64 = await self._extract_image_from_reply()
            if not image_b64:
                await self.send_text(pick(NO_REFERENCE_IMAGE_HINTS, "no_reference_image"))
                return False, "未找到引用图片", True

            # 获取用户和群组信息
            user_id = str(self.message.user_info.user_id)
            group_id = str(self.message.group_info.group_id) if self.message.group_info else None

            # 生成图片（图生图默认保持原图尺寸1024x1024）
            strength_text = f"，修改强度 {strength}" if strength else ""
            await self.send_text(pick(START_EDITING_HINTS, "start_editing").format(strength=strength_text))
            
            success, message, image_path = await image_service.generate_image(
                prompt=prompt,
                user_id=user_id,
                group_id=group_id,
                width=1024,
                height=1024,
                is_img2img=True,
                img_base64=image_b64,
                strength=strength
            )

            if success and image_path:
                # 使用工具类读取并发送图片
                success_read, msg, img_b64 = ImageUtils.read_image_as_base64(image_path)
                if success_read and img_b64:
                    await self.send_image(img_b64)
                    await self.send_text(pick(EDIT_SUCCESS_HINTS, "edit_success"))
                    # 保留临时文件用于后续查看
                    ImageUtils.cleanup_temp_file(image_path, keep_file=True)
                    return True, "图片编辑成功", True
                else:
                    await self.send_text(pick(ERROR_HINTS, "error").format(error=humanize_error(msg)))
                    return False, msg, True
            else:
                await self.send_text(pick(GENERATE_ERROR_HINTS, "generate_error").format(error=humanize_error(message)))
                return False, message, True

        except Exception as e:
            logger.error(f"执行 /nai_edit 命令时出错: {e}", exc_info=True)
            await self.send_text(pick(ERROR_HINTS, "error").format(error=humanize_error(str(e))))
            return False, "命令执行异常", True
    
    def _parse_args(self, args: list[str]) -> tuple[str, Optional[float]]:
        """
        解析命令参数
        
        Args:
            args: 参数列表
            
        Returns:
            (提示词, 强度值或None)
        """
        prompt_parts = []
        strength = None

        for arg in args:
            try:
                # 尝试解析为强度值
                val = float(arg)
                if 0.1 <= val <= 0.99:
                    strength = val
                else:
                    prompt_parts.append(arg)
            except ValueError:
                prompt_parts.append(arg)

        prompt = " ".join(prompt_parts)
        if not prompt:
            prompt = "masterpiece, best quality"
        
        return prompt, strength

    async def _extract_image_from_reply(self) -> Optional[str]:
        """从引用消息中提取图片的base64编码"""
        # TODO: 实现从消息中提取引用图片的功能
        # 需要根据框架实际的消息结构来实现
        logger.warning("图生图功能暂未实现，需要框架支持获取引用消息中的图片")
        return None


class VibeManagementCommand(PlusCommand):
    """
    Vibe 管理命令集合
    """

    command_name: str = "nai_vibe"
    command_description: str = "Vibe 参考图管理"
    command_aliases: ClassVar[list[str]] = []
    command_usage = "/nai_vibe <子命令> [参数]"

    @require_permission("plugin.image_generator_plugin.command.use")
    async def execute(self, args: CommandArgs) -> tuple[bool, str, bool]:
        """
        执行Vibe管理命令
        """
        all_args = args.get_args()
        if not all_args:
            help_text = """Vibe 管理命令帮助：

/nai_vibe list - 看看素材库里有什么
/nai_vibe add <文件名> - 把素材加入参考
/nai_vibe status - 查看当前的Vibe设置
/nai_vibe clear - 清空所有Vibe
/nai_vibe info - 查询账号信息
"""
            await self.send_text(help_text)
            return True, "显示帮助", True

        subcommand = all_args[0].lower()
        sub_args = all_args[1:] if len(all_args) > 1 else []

        try:
            image_service = ImageGeneratorService.get_instance()
            if not image_service:
                raise RuntimeError("ImageGeneratorService 未初始化")

            user_id = str(self.message.user_info.user_id)

            if subcommand in ["list", "列表"]:
                success, message = image_service.list_vibe_files()
                await self.send_text(message)
                return success, message, True

            elif subcommand in ["add", "添加", "加载"]:
                if not sub_args:
                    await self.send_text("诶，请提供文件名呀")
                    return False, "缺少文件名参数", True

                file_name = " ".join(sub_args)
                success, message = await image_service.load_vibe_from_file(user_id, file_name)
                await self.send_text(message)
                return success, message, True

            elif subcommand in ["status", "状态"]:
                message = image_service.get_vibe_status(user_id)
                await self.send_text(message)
                return True, message, True

            elif subcommand in ["clear", "清空"]:
                message = image_service.clear_vibes(user_id)
                await self.send_text(message)
                return True, message, True

            elif subcommand in ["info", "账号", "信息"]:
                success, message = await image_service.get_user_info()
                await self.send_text(message)
                return success, message, True

            else:
                await self.send_text(f"唔，不认识这个子命令呢: {subcommand}")
                return False, "未知子命令", True

        except Exception as e:
            logger.error(f"执行 /nai_vibe 命令时出错: {e}", exc_info=True)
            await self.send_text(pick(ERROR_HINTS, "error").format(error=humanize_error(str(e))))
            return False, "命令执行异常", True
