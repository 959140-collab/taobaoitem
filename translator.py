"""
阿里云电商翻译 API 公共模块。
供 main.py 和 woo_uploader.py 共享调用。
"""

import time


def create_client(config):
    """根据 config 创建阿里云翻译 Client，返回 Client 或 None。"""
    aliyun = config.get("aliyun", {})
    ak_id = aliyun.get("access_key_id", "")
    ak_sec = aliyun.get("access_key_secret", "")
    if not ak_id or not ak_sec:
        return None
    try:
        from alibabacloud_alimt20181012.client import Client
        from alibabacloud_tea_openapi import models as open_api_models
        return Client(open_api_models.Config(
            access_key_id=ak_id,
            access_key_secret=ak_sec,
            endpoint="mt.aliyuncs.com"
        ))
    except Exception as e:
        print(f"[translator] 创建 Client 失败: {e}")
        return None


def translate_one(client, text, source="zh", target="en"):
    """翻译单条文本，返回翻译结果字符串或 None。"""
    if not text or not text.strip():
        return None
    if client is None:
        return None
    try:
        from alibabacloud_alimt20181012 import models as alimt_models
        resp = client.translate_ecommerce(alimt_models.TranslateECommerceRequest(
            source_language=source,
            target_language=target,
            source_text=text,
            format_type="text",
            scene="title"
        ))
        return resp.body.data.translated or ""
    except Exception as e:
        print(f"[translator] 翻译失败 ({text[:20]}...): {e}")
        return None


def translate_text(text, config, source="zh", target="en"):
    """翻译单条文本（自管理 Client），返回翻译结果字符串（失败返回空串）。"""
    client = create_client(config)
    result = translate_one(client, text, source, target)
    return result if result is not None else ""


def translate_batch(texts, config, source="zh", target="en"):
    """批量翻译，返回与 texts 等长的结果列表（失败项为 None）。"""
    client = create_client(config)
    if client is None:
        return [None] * len(texts)
    results = []
    for text in texts:
        results.append(translate_one(client, text, source, target))
        time.sleep(0.1)
    return results
