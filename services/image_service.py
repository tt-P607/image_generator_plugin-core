"""
图片生成服务
处理与NovelAI/IdleCloud API的交互逻辑
"""
import asyncio
import base64
import json
import os
import random
import time
import urllib.parse
import uuid
from pathlib import Path
from typing import Optional, Dict, List, Any

import aiohttp
from PIL import Image

from src.common.logger import get_logger

logger = get_logger("image_generator_plugin.service")


class ImageGeneratorService:
    """
    图片生成服务类
    负责与NovelAI/IdleCloud API交互，处理图片生成、Vibe编码等功能
    """
    
    # 单例实例
    _instance: Optional['ImageGeneratorService'] = None
    
    # 类级别的任务队列和锁，确保所有实例共享同一队列（防止429封号）
    _task_queue = asyncio.Queue()
    _queue_worker_started = False
    _queue_lock = asyncio.Lock()

    def __init__(self, get_config_func, plugin_dir: Path):
        """初始化服务"""
        self.get_config = get_config_func
        self.plugin_dir = plugin_dir

        # 运行时状态
        self.current_key_index = 0
        self.last_request_time = 0
        self.user_vibes: Dict[str, List[Dict]] = {}
        self.cookie_jar = aiohttp.CookieJar(unsafe=True)
        self.is_logged_in = False
        
        # 配置将在 initialize() 中加载
        self.api_keys = []
        self.username = ""
        self.password = ""
        self.base_url = ""
        self.proxy = ""
        self.cooldown = 20
        self.model = ""
        self.noise_schedule = ""
        self.resolution = ""
        self.steps = 28
        self.scale = 5.0
        self.sampler = ""
        self.prompt_guidance_rescale = 0.0
        self.negative_prompt = ""
        self.character_prompt = ""
        self.max_vibes = 4
        self.img2img_default_strength = 0.7
        self.temp_dir = None
        self.vibe_storage_dir = None

    @classmethod
    def get_instance(cls) -> Optional['ImageGeneratorService']:
        """获取服务单例实例"""
        return cls._instance
    
    @classmethod
    def set_instance(cls, instance: 'ImageGeneratorService'):
        """设置服务单例实例"""
        cls._instance = instance

    async def initialize(self):
        """初始化服务"""
        # 设置单例实例
        ImageGeneratorService.set_instance(self)
        
        # 加载配置
        self.api_keys = self.get_config("api.api_keys", [])
        self.username = self.get_config("api.username", "")
        self.password = self.get_config("api.password", "")
        self.base_url = self.get_config("api.base_url", "https://image.novelai.net/ai/generate-image")
        self.proxy = self.get_config("api.proxy", "")
        self.cooldown = self.get_config("api.cooldown", 20)
        
        self.model = self.get_config("generation.model", "nai-diffusion-4-5-curated")
        self.noise_schedule = self.get_config("generation.noise_schedule", "karras")
        self.resolution = self.get_config("generation.resolution", "1024x1024")
        self.steps = self.get_config("generation.steps", 28)
        self.scale = self.get_config("generation.scale", 5.0)
        self.sampler = self.get_config("generation.sampler", "k_euler")
        self.prompt_guidance_rescale = self.get_config("generation.prompt_guidance_rescale", 0.0)
        self.negative_prompt = self.get_config("generation.negative_prompt", "")
        self.character_prompt = self.get_config("generation.character_prompt", "1girl, beautiful detailed eyes, long pink hair, blue eyes, elf ears")
        
        self.max_vibes = self.get_config("advanced.max_vibes", 4)
        self.img2img_default_strength = self.get_config("advanced.img2img_default_strength", 0.7)
        
        # 初始化目录
        temp_dir = self.get_config("advanced.temp_dir", "temp_images")
        vibe_dir = self.get_config("advanced.vibe_storage_dir", "vibes")
        command_dir = self.get_config("advanced.command_images_dir", "command_images")  # 命令生成图片目录
        
        self.temp_dir = self.plugin_dir / temp_dir
        self.vibe_storage_dir = self.plugin_dir / vibe_dir
        self.command_images_dir = self.plugin_dir / command_dir  # 新增
        
        # 创建必要的目录
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.vibe_storage_dir.mkdir(parents=True, exist_ok=True)
        self.command_images_dir.mkdir(parents=True, exist_ok=True)  # 新增

        # 检查配置
        if not self.api_keys:
            logger.warning("未配置 API Key，图片生成功能将不可用")

        # 如果配置了账号密码，尝试登录
        if self.username and self.password:
            asyncio.create_task(self._do_login())

        # 启动全局任务队列处理器（防止429封号）
        await self._start_queue_worker()

        logger.info("图片生成服务初始化完成")

    async def _start_queue_worker(self):
        """启动全局任务队列处理器"""
        async with ImageGeneratorService._queue_lock:
            if not ImageGeneratorService._queue_worker_started:
                ImageGeneratorService._queue_worker_started = True
                asyncio.create_task(self._queue_worker())
                logger.info("全局生图任务队列处理器已启动（防429封号）")

    async def _queue_worker(self):
        """队列处理器：串行处理所有生图任务"""
        while True:
            task_func = None
            result_future = None
            try:
                # 从队列获取任务
                task_func, result_future = await ImageGeneratorService._task_queue.get()
                
                # 执行任务
                result = await task_func()
                
                # 只在 future 未完成时设置结果（防止重复设置导致 invalid state）
                if not result_future.done():
                    result_future.set_result(result)
                else:
                    logger.warning("任务结果 future 已完成，跳过设置结果")
                    
            except Exception as e:
                logger.error(f"队列处理器捕获异常: {e}", exc_info=True)
                # 只在 future 存在且未完成时设置异常
                if result_future is not None and not result_future.done():
                    try:
                        result_future.set_exception(e)
                    except Exception as set_ex:
                        logger.error(f"设置异常失败: {set_ex}", exc_info=True)
            finally:
                # 确保任务标记为完成
                if task_func is not None:
                    try:
                        ImageGeneratorService._task_queue.task_done()
                    except Exception as done_ex:
                        logger.error(f"标记任务完成失败: {done_ex}", exc_info=True)
                        
                # 避免CPU占用过高
                await asyncio.sleep(0.01)

    async def _enqueue_task(self, task_func):
        """将任务加入队列并等待结果"""
        result_future = asyncio.Future()
        await ImageGeneratorService._task_queue.put((task_func, result_future))
        logger.info(f"任务已加入队列，当前队列长度: {ImageGeneratorService._task_queue.qsize()}")
        return await result_future

    async def cleanup(self):
        """清理服务资源"""
        # 清理临时文件
        try:
            if self.temp_dir.exists():
                for file in self.temp_dir.iterdir():
                    if file.is_file():
                        file.unlink()
            logger.info("临时文件清理完成")
        except Exception as e:
            logger.error(f"清理临时文件失败: {e}")

    async def _do_login(self):
        """登录账号以使用Vibe编码功能"""
        logger.info(f"正在尝试登录账号: {self.username}")
        url = f"{self.base_url}/login_no_captcha"
        payload = {"username": self.username, "password": self.password}

        try:
            async with aiohttp.ClientSession(cookie_jar=self.cookie_jar) as session:
                async with session.post(url, json=payload) as resp:
                    if resp.status == 200:
                        self.is_logged_in = True
                        logger.info("登录成功，Session已保存")
                    else:
                        text = await resp.text()
                        logger.error(f"登录失败 ({resp.status}): {text}")
                        self.is_logged_in = False
        except Exception as e:
            logger.error(f"登录请求异常: {e}")
            self.is_logged_in = False


    def _get_current_api_key(self) -> Optional[str]:
        """获取当前API Key"""
        if not self.api_keys:
            return None
        return self.api_keys[self.current_key_index]

    def _rotate_api_key(self):
        """轮换API Key"""
        if len(self.api_keys) > 1:
            self.current_key_index = (self.current_key_index + 1) % len(self.api_keys)
            logger.info(f"切换到API Key {self.current_key_index + 1}/{len(self.api_keys)}")

    def check_cooldown(self) -> tuple[bool, int]:
        """检查冷却时间"""
        now = time.time()
        elapsed = now - self.last_request_time
        if elapsed < self.cooldown:
            return False, int(self.cooldown - elapsed)
        return True, 0
    
    def _merge_negative_prompts(self, user_negative: Optional[str] = None) -> str:
        """
        合并负面提示词：系统通用 + AI特殊场景
        
        Args:
            user_negative: AI提供的特殊场景负面提示词
            
        Returns:
            合并后的完整负面提示词
        """
        # 系统通用负面提示词（来自配置）
        base_negative = self.negative_prompt
        
        # 如果AI提供了特殊场景的负面提示词，合并两者
        if user_negative:
            # 去重并合并
            base_tags = set(tag.strip() for tag in base_negative.split(',') if tag.strip())
            user_tags = set(tag.strip() for tag in user_negative.split(',') if tag.strip())
            all_tags = base_tags | user_tags
            return ', '.join(sorted(all_tags))
        
        return base_negative

    def construct_payload(
        self,
        prompt: str,
        user_id: str,
        is_img2img: bool = False,
        img_base64: Optional[str] = None,
        strength: Optional[float] = None,
        negative_prompt: Optional[str] = None,
        width: int = 1024,
        height: int = 1024,
    ) -> dict:
        """构造API请求payload"""
        # 使用传入的width/height参数，而不是从配置解析
        # （配置中的resolution只作为默认值使用）
        
        # 判断使用哪种API格式
        is_novelai_official = "novelai.net" in self.base_url and "idlecloud" not in self.base_url
        
        if is_novelai_official:
            # NovelAI 官方 API 格式
            is_v4_model = "diffusion-4" in self.model
            is_v3_model = "diffusion-3" in self.model
            
            parameters = {
                "width": width,
                "height": height,
                "scale": self.scale,
                "steps": self.steps,
                "sampler": self.sampler,
                "seed": random.randint(0, 9999999999),
                "n_samples": 1,
                "ucPreset": 0,
                "qualityToggle": True,
                "sm": False,
                "sm_dyn": False,
                "noise_schedule": self.noise_schedule if is_v4_model else "native",
            }
            
            # V4.5模型使用新的params_version和caption结构
            if is_v4_model:
                merged_negative = self._merge_negative_prompts(negative_prompt)
                parameters.update({
                    "params_version": 3,
                    "cfg_rescale": 0,
                    "autoSmea": False,
                    "legacy": False,
                    "legacy_v3_extend": False,
                    "legacy_uc": False,
                    "add_original_image": True,
                    "controlnet_strength": 1,
                    "dynamic_thresholding": False,
                    "prefer_brownian": True,
                    "normalize_reference_strength_multiple": True,
                    "use_coords": True,
                    "inpaintImg2ImgStrength": 1,
                    "deliberate_euler_ancestral_bug": False,
                    "skip_cfg_above_sigma": None,
                    "characterPrompts": [],
                    "stream": "msgpack",
                    "v4_prompt": {
                        "caption": {
                            "base_caption": prompt,
                            "char_captions": []
                        },
                        "use_coords": True,
                        "use_order": True
                    },
                    "v4_negative_prompt": {
                        "caption": {
                            "base_caption": merged_negative,
                            "char_captions": []
                        },
                        "legacy_uc": False
                    },
                    "negative_prompt": merged_negative,
                    "reference_image_multiple": [],
                    "reference_information_extracted_multiple": [],
                    "reference_strength_multiple": []
                })
            # V3使用negative_prompt字段
            elif is_v3_model:
                parameters["negative_prompt"] = self._merge_negative_prompts(negative_prompt)
            
            payload = {
                "input": prompt,
                "model": self.model,
                "action": "generate",
                "parameters": parameters
            }
            
            # V4.5还需要添加顶层字段
            if is_v4_model:
                payload["use_new_shared_trial"] = True
            
            # 图生图
            if is_img2img and img_base64:
                if strength is None:
                    strength = self.img2img_default_strength
                payload["action"] = "img2img"
                payload["parameters"].update({
                    "image": img_base64,
                    "strength": strength,
                    "noise": 0.0,
                })
        else:
            # IdleCloud 格式
            payload = {
                "model": self.model,
                "positivePrompt": prompt,
                "negativePrompt": self.negative_prompt,
                "width": width,
                "height": height,
                "steps": self.steps,
                "scale": self.scale,
                "promptGuidanceRescale": self.prompt_guidance_rescale,
                "sampler": self.sampler,
                "seed": random.randint(0, 4294967295),
                "sm": False,
                "sm_dyn": False,
            }

            # V4模型特殊参数
            if "diffusion-4" in self.model:
                payload.update({
                    "noise_schedule": self.noise_schedule,
                    "prefer_brownian": True,
                    "decrisp": False,
                    "variety": False,
                    "use_coords": False,
                    "characterPrompts": [],
                    "v4_prompt_char_captions": [],
                    "v4_negative_prompt_char_captions": [],
                })

                # Vibe导入
                if user_id in self.user_vibes and self.user_vibes[user_id] and not is_img2img:
                    vibes_dicts = self.user_vibes[user_id]
                    logger.info(f"User {user_id} 使用 Vibe，数量: {len(vibes_dicts)}")

                    data_list = []
                    ie_list = []
                    strength_list = []

                    for v in vibes_dicts:
                        data_list.append(v["data"])
                        ie_list.append(v["ie"])
                        strength_list.append(v["strength"])

                    payload.update({
                        "reference_image_multiple": data_list,
                        "reference_information_extracted_multiple": ie_list,
                        "reference_strength_multiple": strength_list,
                    })

            # 图生图参数
            if is_img2img and img_base64:
                if strength is None:
                    strength = self.img2img_default_strength
                payload.update({
                    "action": True,
                    "image": img_base64,
                    "strength": strength,
                    "noise": 0.1,
                })

        return payload

    async def generate_image(
        self,
        prompt: str,
        user_id: str,
        group_id: Optional[str] = None,
        negative_prompt: Optional[str] = None,
        width: int = 1024,
        height: int = 1024,
        is_img2img: bool = False,
        img_base64: Optional[str] = None,
        strength: Optional[float] = None,
        from_command: bool = False,  # 新增：是否来自命令调用
    ) -> tuple[bool, str, Optional[str]]:
        """
        生成图片（通过队列串行执行，防止429封号）
        返回: (是否成功, 消息, 图片路径或None)
        """
        # 将任务加入队列
        async def task():
            return await self._generate_image_internal(
                prompt, user_id, group_id, negative_prompt, width, height, is_img2img, img_base64, strength, from_command=from_command
            )
        
        return await self._enqueue_task(task)

    async def _generate_image_internal(
        self,
        prompt: str,
        user_id: str,
        group_id: Optional[str] = None,
        negative_prompt: Optional[str] = None,
        width: int = 1024,
        height: int = 1024,
        is_img2img: bool = False,
        img_base64: Optional[str] = None,
        strength: Optional[float] = None,
        skip_cooldown: bool = False,  # 404重试时跳过冷却检查
        from_command: bool = False,  # 新增：是否来自命令调用
    ) -> tuple[bool, str, Optional[str]]:
        """
        内部生成图片方法（实际执行逻辑）
        """
        # 检查冷却（404重试时跳过）
        if not skip_cooldown:
            is_ready, wait_time = self.check_cooldown()
            if not is_ready:
                # 在队列中等待冷却时间，而不是返回失败
                logger.info(f"需要等待冷却 {wait_time} 秒，队列中等待...")
                await asyncio.sleep(wait_time)

        # 检查API Key
        api_key = self._get_current_api_key()
        if not api_key:
            return False, "API Key 没配置，联系管理员看看", None

        # 更新最后请求时间（404重试时不更新避免触发429）
        if not skip_cooldown:
            self.last_request_time = time.time()

        # 构造payload
        payload = self.construct_payload(
            prompt, user_id, is_img2img, img_base64, strength,
            negative_prompt=negative_prompt, width=width, height=height
        )

        # 调试信息
        debug_payload = payload.copy()
        if "image" in debug_payload:
            debug_payload["image"] = f"<Base64 data, {len(debug_payload['image'])} chars>"
        if "reference_image_multiple" in debug_payload:
            debug_payload["reference_image_multiple"] = [
                f"<Data_{i}, {len(d)} chars>" 
                for i, d in enumerate(debug_payload["reference_image_multiple"])
            ]
        logger.info(f"请求 payload: {json.dumps(debug_payload, ensure_ascii=False, indent=2)}")

        # 提交任务并轮询结果（带自动重试）
        try:
            result = await self._submit_and_poll(payload, api_key, retry_on_404=True, from_command=from_command)
            
            # 检查是否需要404重试
            if result[0] is None and result[1] == "__RETRY_404__":
                logger.info("🔄 执行404重试，跳过冷却检查...")
                retry_payload = result[2]
                # 递归调用自己，但跳过冷却检查，且不再启用404重试（避免无限递归）
                return await self._generate_image_internal(
                    prompt=prompt,
                    user_id=user_id,
                    group_id=group_id,
                    negative_prompt=negative_prompt,
                    width=width,
                    height=height,
                    is_img2img=is_img2img,
                    img_base64=img_base64,
                    strength=strength,
                    skip_cooldown=True  # 关键：跳过冷却检查
                )
            
            return result
        except Exception as e:
            logger.error(f"图片生成失败: {e}")
            return False, f"生成失败了：{str(e)}", None

    async def _submit_and_poll(
        self, payload: dict, api_key: str, retry_on_404: bool = False, from_command: bool = False
    ) -> tuple[bool, str, Optional[str]]:
        """提交任务并获取结果（支持NovelAI官方API和IdleCloud）
        
        Args:
            payload: 请求参数
            api_key: API密钥
            retry_on_404: 遇到连续404时是否自动重试（等10秒后重新发起）
            from_command: 是否来自命令调用
        """
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        # 配置代理（如果有）
        connector = None
        if self.proxy:
            connector = aiohttp.TCPConnector()
            logger.info(f"使用代理: {self.proxy}")

        async with aiohttp.ClientSession(connector=connector) as session:
            # 提交任务
            try:
                # 根据base_url判断使用哪种API格式
                is_novelai_official = "novelai.net" in self.base_url and "idlecloud" not in self.base_url
                
                request_kwargs = {
                    "json": payload,
                    "headers": headers,
                    "timeout": aiohttp.ClientTimeout(total=60 if is_novelai_official else 30)
                }
                if self.proxy:
                    request_kwargs["proxy"] = self.proxy
                
                url = self.base_url if is_novelai_official else f"{self.base_url}/generate_image"
                
                # NovelAI官方API的429处理：等待重试而不是立即失败
                max_429_retries = 3
                retry_delay = 20  # 每次等待20秒
                
                for attempt in range(max_429_retries + 1):
                    async with session.post(url, **request_kwargs) as resp:
                        if resp.status == 429:
                            if is_novelai_official and attempt < max_429_retries:
                                # NovelAI官方：429表示有并发请求，等待后重试
                                logger.warning(f"遇到429错误，{retry_delay}秒后重试 (尝试 {attempt + 1}/{max_429_retries})")
                                await asyncio.sleep(retry_delay)
                                continue
                            else:
                                # IdleCloud或重试次数用尽：切换Key
                                self._rotate_api_key()
                                return False, f"请求太频繁了，已经重试了{attempt}次，等会儿再试吧", None

                        if resp.status != 200 and resp.status != 201:
                            err = await resp.text()
                            try:
                                import orjson
                                msg = orjson.loads(err).get("message", err)
                            except:
                                msg = err
                            return False, f"请求失败了 ({resp.status}): {msg}", None

                        # NovelAI 官方API直接返回结果
                        if is_novelai_official:
                            content_type = resp.headers.get('Content-Type', '')
                            img_data = await resp.read()
                            
                            # 检查实际文件头，而不是只依赖Content-Type
                            # ZIP文件头: 504b0304
                            # PNG文件头: 89504e47
                            if img_data[:4] == b'PK\x03\x04':  # ZIP文件
                                logger.info("检测到ZIP格式，开始解压...")
                                return await self._extract_image_from_zip(img_data, from_command=from_command)
                            elif img_data[:4] == b'\x89PNG':  # PNG文件
                                logger.info("检测到PNG格式，直接保存...")
                                return await self._save_image_from_bytes(img_data, from_command=from_command)
                            else:
                                # 未知格式，尝试按原样保存
                                logger.warning(f"未知文件格式，前4字节: {img_data[:4].hex()}")
                                return await self._save_image_from_bytes(img_data, from_command=from_command)
                        
                        # IdleCloud 返回job_id，需要轮询
                        else:
                            import orjson
                            data = orjson.loads(await resp.read())
                            job_id = data.get("job_id")

                            if not job_id:
                                return False, "没拿到任务ID，再试一次吧", None
                            break  # 成功获取job_id，退出429重试循环

            except asyncio.TimeoutError:
                return False, "请求超时了，网络不太好", None
            except Exception as e:
                logger.error(f"请求异常: {e}", exc_info=True)
                return False, f"网络出问题了：{e}", None

            # IdleCloud 轮询逻辑
            if not is_novelai_official:
                safe_job_id = urllib.parse.quote(job_id, safe="")
                start_time = time.time()
                max_wait_time = 180
                consecutive_404_count = 0  # 连续404计数器

                while time.time() - start_time < max_wait_time:
                    try:
                        get_kwargs = {
                            "headers": headers,
                            "timeout": aiohttp.ClientTimeout(total=30)  # 增加超时时间
                        }
                        if self.proxy:
                            get_kwargs["proxy"] = self.proxy
                            
                        async with session.get(
                            f"{self.base_url}/get_result/{safe_job_id}",
                            **get_kwargs
                        ) as resp:
                            if resp.status == 404:
                                consecutive_404_count += 1
                                logger.warning(f"轮询状态码异常: 404 (连续{consecutive_404_count}次)")
                                
                                # 连续3次404，任务可能已被删除
                                if consecutive_404_count >= 3:
                                    logger.error("连续3次404，任务可能已被删除或超时")
                                    
                                    # 如果启用了404重试，等待22秒后重新发起（避免触发21秒防风控）
                                    if retry_on_404:
                                        logger.info("⏳ 22秒后将使用相同提示词重新发起生成（避免触发风控）...")
                                        await asyncio.sleep(22)
                                        logger.info("🔄 重新发起图片生成请求（跳过冷却检查）")
                                        # 通过回到上层函数，跳过冷却检查直接重新提交
                                        # 返回特殊标记，让上层知道需要重试
                                        return None, "__RETRY_404__", payload
                                    
                                    return False, "❌ 任务结果已失效，请重试", None
                                
                                await asyncio.sleep(1)  # 404后快速重试
                                continue
                            
                            # 成功响应，重置404计数器
                            consecutive_404_count = 0
                            
                            if resp.status in [200, 202]:
                                # 读取原始字节数据
                                raw_data = await resp.read()
                                logger.info(f"轮询响应大小: {len(raw_data)} 字节")
                                
                                # 使用标准库json解析
                                try:
                                    import json as std_json
                                    data = std_json.loads(raw_data.decode('utf-8'))
                                except Exception as e:
                                    logger.error(f"JSON解析失败: {e}, 数据前100字节: {raw_data[:100]}")
                                    await asyncio.sleep(3)
                                    continue
                                    
                                status = data.get("status")
                                logger.info(f"任务状态: {status}")

                                if status == "completed":
                                    image_data = data.get("image_base64")
                                    
                                    if not image_data:
                                        # 检查响应大小，如果太小可能数据还在准备中
                                        if len(raw_data) < 1000:
                                            logger.info(f"任务completed但响应太小({len(raw_data)}字节)，数据可能还在准备，1秒后快速重试...")
                                            await asyncio.sleep(1)  # completed后快速重试
                                            continue
                                        else:
                                            logger.warning(f"任务completed但无image_base64字段，响应大小: {len(raw_data)}, 字段: {list(data.keys())}")
                                            await asyncio.sleep(1)
                                            continue
                                    
                                    logger.info(f"成功获取图片数据，长度: {len(image_data)}")
                                    
                                    # 处理base64数据
                                    b64_data = image_data
                                    if "," in b64_data:
                                        b64_data = b64_data.split(",", 1)[1]

                                    # 生成唯一文件名
                                    filename = f"{uuid.uuid4()}.png"
                                    filepath = self.temp_dir / filename
                                    
                                    # 确保目录存在
                                    self.temp_dir.mkdir(parents=True, exist_ok=True)
                                    
                                    logger.info(f"准备保存图片到: {filepath}")

                                    try:
                                        # 解码base64
                                        img_bytes = base64.b64decode(b64_data)
                                        img_size = len(img_bytes)
                                        logger.info(f"解码后图片大小: {img_size} 字节 ({img_size/1024:.2f} KB)")
                                        
                                        if img_size == 0:
                                            logger.error("解码后图片大小为0")
                                            return False, "❌ 图片数据为空", None
                                        
                                        # 写入文件（强制刷新到磁盘）
                                        with open(filepath, "wb") as f:
                                            f.write(img_bytes)
                                            f.flush()  # 强制刷新缓冲区
                                            import os
                                            os.fsync(f.fileno())  # 强制同步到磁盘
                                        
                                        # 验证文件是否真的存在且大小正确
                                        if not filepath.exists():
                                            logger.error(f"文件写入后不存在: {filepath}")
                                            return False, "❌ 文件保存失败（文件不存在）", None
                                        
                                        actual_size = filepath.stat().st_size
                                        if actual_size == 0:
                                            logger.error(f"文件大小为0: {filepath}")
                                            return False, "❌ 文件保存失败（大小为0）", None
                                        
                                        if actual_size != img_size:
                                            logger.warning(f"文件大小不匹配: 期望{img_size}, 实际{actual_size}")
                                        
                                        logger.info(f"✅ 图片已成功保存: {filepath}, 大小: {actual_size} 字节 ({actual_size/1024:.2f} KB)")
                                        
                                        return True, "锵锵！画好啦~", str(filepath)
                                        
                                    except Exception as e:
                                        logger.error(f"保存图片失败: {e}", exc_info=True)
                                        return False, f"保存图片时出问题了：{e}", None
                                
                                elif status == "failed":
                                    error_msg = data.get("error", "未知错误")
                                    return False, f"生成失败了，试试换个提示词吧: {error_msg}", None
                                
                                # processing状态，正常间隔等待
                                await asyncio.sleep(2)
                            else:
                                consecutive_404_count += 1
                                logger.warning(f"轮询状态码异常: {resp.status} (连续异常{consecutive_404_count}次)")
                                
                                # 连续3次异常状态码
                                if consecutive_404_count >= 3:
                                    logger.error(f"连续3次异常状态码，停止重试")
                                    return False, "❌ API响应异常，请稍后重试", None
                                    
                                await asyncio.sleep(3)

                    except asyncio.TimeoutError:
                        logger.warning("轮询超时，继续重试")
                        await asyncio.sleep(2)
                    except Exception as e:
                        logger.warning(f"轮询异常: {e}")
                        await asyncio.sleep(2)

                return False, "❌ 任务超时，生成失败", None

    async def _extract_image_from_zip(self, zip_data: bytes, from_command: bool = False) -> tuple[bool, str, Optional[str]]:
        """从 ZIP 文件中提取图片"""
        import zipfile
        import io
        
        try:
            with zipfile.ZipFile(io.BytesIO(zip_data)) as zf:
                # 获取第一个图片文件
                for filename in zf.namelist():
                    if filename.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                        img_data = zf.read(filename)
                        return await self._save_image_from_bytes(img_data, from_command=from_command)
            return False, "❌ ZIP 文件中没有找到图片", None
        except Exception as e:
            logger.error(f"解压 ZIP 失败: {e}")
            return False, f"❌ 解压失败: {e}", None

    async def _save_image_from_base64(self, b64_data: str, from_command: bool = False) -> tuple[bool, str, Optional[str]]:
        """从 base64 字符串保存图片"""
        try:
            if "," in b64_data:
                b64_data = b64_data.split(",", 1)[1]
            
            img_data = base64.b64decode(b64_data)
            return await self._save_image_from_bytes(img_data, from_command=from_command)
        except Exception as e:
            logger.error(f"Base64 解码失败: {e}")
            return False, f"❌ 图片解码失败: {e}", None

    async def _save_image_from_bytes(self, img_data: bytes, from_command: bool = False) -> tuple[bool, str, Optional[str]]:
        """从字节数据保存图片
        
        Args:
            img_data: 图片字节数据
            from_command: 是否来自命令调用（True=保存到command_images，False=保存到temp_images）
        """
        try:
            # 验证数据不为空
            if not img_data or len(img_data) == 0:
                logger.error("图片数据为空")
                return False, "❌ 图片数据为空", None
            
            # 检查文件格式
            if img_data[:4] == b'\x89PNG':
                logger.info(f"确认PNG格式，大小: {len(img_data)} bytes")
            elif img_data[:4] == b'PK\x03\x04':
                logger.error("这是ZIP文件，应该先解压！")
                return False, "❌ 错误：收到ZIP文件但未解压", None
            else:
                logger.warning(f"未知文件格式，前8字节: {img_data[:8].hex()}")
            
            # 根据来源选择保存目录
            save_dir = self.command_images_dir if from_command else self.temp_dir
            filename = f"{uuid.uuid4()}.png"
            filepath = save_dir / filename
            
            # 确保目录存在
            save_dir.mkdir(parents=True, exist_ok=True)
            
            # 写入文件并强制刷新
            with open(filepath, "wb") as f:
                f.write(img_data)
                f.flush()
                import os
                os.fsync(f.fileno())
            
            # 验证文件大小
            actual_size = filepath.stat().st_size
            if actual_size != len(img_data):
                logger.warning(f"文件大小不匹配: 期望{len(img_data)}, 实际{actual_size}")
            
            # 尝试用PIL验证图片
            try:
                from PIL import Image
                with Image.open(filepath) as img:
                    img.verify()
                    # 重新打开获取格式信息（verify后需要重新打开）
                with Image.open(filepath) as img:
                    logger.info(f"图片验证成功: {filepath}, 格式: {img.format}, 尺寸: {img.size}")
            except Exception as verify_error:
                logger.warning(f"PIL验证失败（但文件已保存）: {verify_error}")
                # 不返回失败，因为文件已保存，可能只是PIL版本问题
            
            logger.info(f"图片已保存: {filepath}")
            return True, "✅ 图片生成成功", str(filepath)
        except Exception as e:
            logger.error(f"保存图片失败: {e}", exc_info=True)
            return False, f"❌ 保存图片失败: {e}", None

    async def perform_vibe_encode(
        self, raw_image_b64: str, ie_value: float
    ) -> str:
        """执行Vibe编码（需要登录）"""
        if not self.is_logged_in:
            raise Exception("未登录，无法使用Vibe编码功能")

        payload = {
            "image": raw_image_b64,
            "information_extracted": ie_value,
            "model": self.model,
        }

        url = f"{self.base_url}/encode-vibe"

        async with aiohttp.ClientSession(cookie_jar=self.cookie_jar) as session:
            async with session.post(
                url, json=payload, timeout=aiohttp.ClientTimeout(total=30)
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    encoding = data.get("encoding")
                    if encoding:
                        logger.info(f"云端 Vibe 编码成功，长度: {len(encoding)}")
                        return encoding
                    else:
                        raise Exception("响应无 encoding 字段")
                else:
                    text = await resp.text()
                    raise Exception(f"HTTP {resp.status}: {text}")

    def add_vibe(self, user_id: str, vibe_data: dict) -> tuple[bool, str]:
        """添加Vibe到用户缓存"""
        if user_id not in self.user_vibes:
            self.user_vibes[user_id] = []

        if len(self.user_vibes[user_id]) >= self.max_vibes:
            return False, f"❌ 最多同时叠加 {self.max_vibes} 个 Vibe"

        self.user_vibes[user_id].append(vibe_data)
        count = len(self.user_vibes[user_id])
        return True, f"✅ 已添加 Vibe ({count}/{self.max_vibes})"

    def clear_vibes(self, user_id: str) -> str:
        """清空用户的Vibe缓存"""
        self.user_vibes[user_id] = []
        return "✅ 已清空所有 Vibe 设置"

    def get_vibe_status(self, user_id: str) -> str:
        """获取用户的Vibe状态"""
        vibes = self.user_vibes.get(user_id, [])
        if not vibes:
            return "📋 当前未加载任何 Vibe"

        msg = f"📋 当前已加载 {len(vibes)} 个 Vibe:\n"
        for i, v in enumerate(vibes):
            # 通过数据长度判断是否为向量编码
            is_vector = len(v["data"]) < 50000
            type_str = "向量" if is_vector else "原图"
            msg += f"{i + 1}. [{type_str}] IE:{v['ie']}, Str:{v['strength']}\n"
        return msg

    def list_vibe_files(self) -> tuple[bool, str]:
        """列出Vibe素材库文件"""
        try:
            allowed_extensions = (
                ".png", ".jpg", ".jpeg", ".webp",
                ".txt", ".json", ".naiv4vibe", ".naiv4vibebundle"
            )
            files = [
                f.name for f in self.vibe_storage_dir.iterdir()
                if f.is_file() and f.suffix.lower() in allowed_extensions
            ]

            if not files:
                return True, "📂 素材库为空"

            msg = "📂 素材库文件列表:\n" + "\n".join([f"• {f}" for f in files])
            msg += "\n\n💡 使用 /nai_vibe_add [文件名] 加载素材"
            return True, msg

        except Exception as e:
            logger.error(f"列出素材库文件失败: {e}")
            return False, f"❌ 读取素材库失败: {e}"

    async def load_vibe_from_file(
        self, user_id: str, file_name: str
    ) -> tuple[bool, str]:
        """从文件加载Vibe"""
        # 查找文件（支持模糊匹配）
        final_filename = None
        exact_path = self.vibe_storage_dir / file_name

        if exact_path.exists():
            final_filename = file_name
        else:
            # 模糊匹配
            try:
                allowed_extensions = (
                    ".png", ".jpg", ".jpeg", ".webp",
                    ".txt", ".json", ".naiv4vibe", ".naiv4vibebundle"
                )
                all_files = [
                    f.name for f in self.vibe_storage_dir.iterdir()
                    if f.is_file() and f.suffix.lower() in allowed_extensions
                ]

                candidates = [f for f in all_files if file_name.lower() in f.lower()]

                if len(candidates) == 0:
                    return False, f"❌ 素材库中找不到包含 '{file_name}' 的文件"
                elif len(candidates) == 1:
                    final_filename = candidates[0]
                else:
                    msg = f"🔍 找到 {len(candidates)} 个类似文件，请提供更精确的名称:\n"
                    msg += "\n".join([f"• {c}" for c in candidates[:5]])
                    if len(candidates) > 5:
                        msg += f"\n...等共 {len(candidates)} 个"
                    return False, msg

            except Exception as e:
                return False, f"❌ 读取素材库失败: {e}"

        # 加载文件
        file_path = self.vibe_storage_dir / final_filename

        try:
            raw_image_b64 = ""
            target_ie = 1.0
            target_strength = 0.6

            file_ext = final_filename.lower()

            # 解析不同格式的文件
            if file_ext.endswith((".txt", ".json", ".naiv4vibe")):
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()

                if content.startswith("{"):
                    # JSON格式
                    data_json = json.loads(content)
                    source_data = {}

                    if "vibes" in data_json and isinstance(data_json["vibes"], list):
                        if len(data_json["vibes"]) > 0:
                            source_data = data_json["vibes"][0]
                    else:
                        source_data = data_json

                    # 获取图片数据
                    if "image" in source_data:
                        raw_image_b64 = source_data["image"]
                    else:
                        return False, "❌ JSON 数据中未找到 image 字段"

                    # 获取参数
                    import_info = source_data.get("importInfo", {})
                    if "information_extracted" in import_info:
                        target_ie = float(import_info["information_extracted"])
                    elif "information_extracted" in source_data:
                        target_ie = float(source_data["information_extracted"])

                    if "strength" in import_info:
                        target_strength = float(import_info["strength"])
                    elif "strength" in source_data:
                        target_strength = float(source_data["strength"])
                else:
                    # 纯Base64文本
                    raw_image_b64 = content
            else:
                # 图片文件
                with open(file_path, "rb") as f:
                    raw_image_b64 = base64.b64encode(f.read()).decode("utf-8")

            if not raw_image_b64:
                return False, "❌ 数据无效"

            # 尝试云端编码
            final_data = raw_image_b64
            is_encoded = False
            fail_msg = ""

            if self.is_logged_in:
                try:
                    final_data = await self.perform_vibe_encode(raw_image_b64, target_ie)
                    is_encoded = True
                except Exception as e:
                    logger.warning(f"云端编码失败: {e}")
                    fail_msg = "⚠️ 云端编码失败，使用原图模式"
            else:
                logger.info("未登录，使用原图模式")
                fail_msg = "ℹ️ 未登录，使用原图模式"

            # 添加到用户Vibe缓存
            vibe_obj = {
                "data": final_data,
                "ie": target_ie,
                "strength": target_strength,
            }

            success, msg = self.add_vibe(user_id, vibe_obj)
            if not success:
                return False, msg

            # 构造返回消息
            type_str = "向量" if is_encoded else "原图"
            current_index = len(self.user_vibes[user_id])

            result_msg = f"✅ 已添加【{final_filename}】\n"
            if fail_msg:
                result_msg += f"{fail_msg}\n"
            result_msg += f"{current_index}. [{type_str}] IE:{target_ie}, Str:{target_strength}"

            return True, result_msg

        except Exception as e:
            logger.error(f"加载Vibe文件失败: {e}")
            return False, f"❌ 加载失败: {e}"

    async def get_user_info(self) -> tuple[bool, str]:
        """查询账号信息"""
        if not self.is_logged_in:
            await self._do_login()
            if not self.is_logged_in:
                return False, "❌ 未配置账号密码或登录失败"

        url = f"{self.base_url}/user_info"
        try:
            async with aiohttp.ClientSession(cookie_jar=self.cookie_jar) as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        info = data.get("user_info", {})
                        sub = info.get("subscription", {})
                        usage = info.get("usage", {})

                        msg = f"👤 账号信息: {info.get('username')}\n"
                        msg += f"💎 订阅: {sub.get('tier')} (¥{sub.get('amount')})\n"
                        msg += f"⏰ 过期: {sub.get('expiration_date')}\n"
                        msg += f"🎨 Vibe编码额度: {usage.get('vibe_encoding_count')} 次\n"
                        msg += f"📊 总请求数: {usage.get('request_count')}"
                        return True, msg
                    else:
                        return False, f"❌ 查询失败: HTTP {resp.status}"
        except Exception as e:
            logger.error(f"查询账号信息失败: {e}")
            return False, f"❌ 异常: {e}"
