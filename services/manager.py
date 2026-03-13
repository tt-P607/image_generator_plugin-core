"""
服务管理器
用于注册和获取全局服务实例
"""
from typing import Any, Optional

_services = {}


def register_service(name: str, service: Any):
    """注册服务"""
    _services[name] = service


def get_service(name: str) -> Optional[Any]:
    """获取服务"""
    return _services.get(name)


def unregister_service(name: str):
    """注销服务"""
    if name in _services:
        del _services[name]
