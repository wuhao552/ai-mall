#!/usr/bin/env python3
"""向 commerce / agent 两个库加载可重复执行的演示数据。

演示数据全部是虚构内容；图片是仓库中带 CC0/公有领域来源说明的实拍素材。
脚本只使用固定 UUID 和 ON CONFLICT DO NOTHING，重复执行不会新增重复记录。
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

PROJECT_ROOT = Path(__file__).resolve().parents[2]
IMAGE_DIR = (
    PROJECT_ROOT / "frontend" / "apps" / "storefront" / "public" / "media" / "products"
)

EXPECTED_COMMERCE_TABLES = {
    "merchants",
    "customers",
    "products",
    "product_variants",
    "cart_items",
    "orders",
    "events",
    "staged_changes",
    "marketing_items",
}
EXPECTED_AGENT_TABLES = {
    "conversations",
    "messages",
    "memory_facts",
    "proactive_actions",
    "processed_events",
}

MERCHANT_ID = "00000000-0000-0000-0000-000000000002"
DEMO_CUSTOMER_ID = "00000000-0000-0000-0000-000000000001"
SECOND_CUSTOMER_ID = "00000000-0000-0000-0000-000000000011"

PRODUCT_COFFEE_ID = "10000000-0000-4000-8000-000000000001"
PRODUCT_WEBCAM_ID = "10000000-0000-4000-8000-000000000002"
PRODUCT_LAMP_ID = "10000000-0000-4000-8000-000000000003"
PRODUCT_BLOCKS_ID = "10000000-0000-4000-8000-000000000004"
PRODUCT_PUZZLE1000_ID = "10000000-0000-4000-8000-000000000005"
PRODUCT_DOGBED_ID = "10000000-0000-4000-8000-000000000006"
PRODUCT_AQUARIUM_ID = "10000000-0000-4000-8000-000000000007"
PRODUCT_PUZZLE300_ID = "10000000-0000-4000-8000-000000000008"
PRODUCT_POSTERS_ID = "10000000-0000-4000-8000-000000000009"
PRODUCT_MONET_PRINT_ID = "10000000-0000-4000-8000-000000000010"
PRODUCT_VANGOGH_PRINT_ID = "10000000-0000-4000-8000-000000000011"
PRODUCT_HOKUSAI_PRINT_ID = "10000000-0000-4000-8000-000000000012"
PRODUCT_WISTERIA_LAMP_ID = "10000000-0000-4000-8000-000000000013"
PRODUCT_CERAMIC_MUG_ID = "10000000-0000-4000-8000-000000000014"
PRODUCT_SILVER_COFFEE_POT_ID = "10000000-0000-4000-8000-000000000015"
PRODUCT_VELVET_CUSHION_ID = "10000000-0000-4000-8000-000000000016"
PRODUCT_CELADON_VASE_ID = "10000000-0000-4000-8000-000000000017"

VARIANT_COFFEE_ID = "20000000-0000-4000-8000-000000000001"
VARIANT_WEBCAM_ID = "20000000-0000-4000-8000-000000000002"
VARIANT_LAMP_WHITE_ID = "20000000-0000-4000-8000-000000000003"
VARIANT_LAMP_BLACK_ID = "20000000-0000-4000-8000-000000000004"
VARIANT_BLOCKS_ID = "20000000-0000-4000-8000-000000000005"
VARIANT_PUZZLE1000_ID = "20000000-0000-4000-8000-000000000006"
VARIANT_DOGBED_ID = "20000000-0000-4000-8000-000000000007"
VARIANT_AQUARIUM_ID = "20000000-0000-4000-8000-000000000008"
VARIANT_PUZZLE300_ID = "20000000-0000-4000-8000-000000000009"
VARIANT_POSTERS_ID = "20000000-0000-4000-8000-000000000010"
VARIANT_MONET_SMALL_ID = "20000000-0000-4000-8000-000000000011"
VARIANT_MONET_LARGE_ID = "20000000-0000-4000-8000-000000000012"
VARIANT_VANGOGH_SMALL_ID = "20000000-0000-4000-8000-000000000013"
VARIANT_VANGOGH_LARGE_ID = "20000000-0000-4000-8000-000000000014"
VARIANT_HOKUSAI_SMALL_ID = "20000000-0000-4000-8000-000000000015"
VARIANT_HOKUSAI_LARGE_ID = "20000000-0000-4000-8000-000000000016"
VARIANT_WISTERIA_LAMP_ID = "20000000-0000-4000-8000-000000000017"
VARIANT_CERAMIC_MUG_ID = "20000000-0000-4000-8000-000000000018"
VARIANT_SILVER_COFFEE_POT_ID = "20000000-0000-4000-8000-000000000019"
VARIANT_VELVET_CUSHION_SMALL_ID = "20000000-0000-4000-8000-000000000020"
VARIANT_VELVET_CUSHION_LARGE_ID = "20000000-0000-4000-8000-000000000021"
VARIANT_CELADON_VASE_ID = "20000000-0000-4000-8000-000000000022"

CART_ITEM_ID = "30000000-0000-4000-8000-000000000001"

ORDER_1_ID = "40000000-0000-4000-8000-000000000001"
ORDER_2_ID = "40000000-0000-4000-8000-000000000002"
ORDER_3_ID = "40000000-0000-4000-8000-000000000003"

CHANGE_RESTOCK_ID = "50000000-0000-4000-8000-000000000001"
CHANGE_LAMP_PRICE_ID = "50000000-0000-4000-8000-000000000002"

EVENT_PRODUCT_VIEWED_ID = "60000000-0000-4000-8000-000000000001"
EVENT_PRICE_CHANGED_ID = "60000000-0000-4000-8000-000000000002"
EVENT_INVENTORY_CHANGED_ID = "60000000-0000-4000-8000-000000000003"
EVENT_ORDER_PLACED_ID = "60000000-0000-4000-8000-000000000004"
EVENT_PROMOTION_ACTIVATED_ID = "60000000-0000-4000-8000-000000000005"
EVENT_CONSENT_UPDATED_ID = "60000000-0000-4000-8000-000000000006"
BEHAVIOR_SESSION_ID = "61000000-0000-4000-8000-000000000001"

CONV_SHOPPING_ID = "70000000-0000-4000-8000-000000000001"
CONV_MERCHANT_ID = "70000000-0000-4000-8000-000000000002"

MESSAGE_SHOP_USER_1 = "71000000-0000-4000-8000-000000000001"
MESSAGE_SHOP_ASSISTANT_1 = "71000000-0000-4000-8000-000000000002"
MESSAGE_SHOP_USER_2 = "71000000-0000-4000-8000-000000000003"
MESSAGE_SHOP_ASSISTANT_2 = "71000000-0000-4000-8000-000000000004"
MESSAGE_MERCHANT_USER_1 = "71000000-0000-4000-8000-000000000005"
MESSAGE_MERCHANT_ASSISTANT_1 = "71000000-0000-4000-8000-000000000006"
MESSAGE_MERCHANT_USER_2 = "71000000-0000-4000-8000-000000000007"
MESSAGE_MERCHANT_ASSISTANT_2 = "71000000-0000-4000-8000-000000000008"

CLIENT_MESSAGE_SHOP_1 = "90000000-0000-4000-8000-000000000001"
CLIENT_MESSAGE_SHOP_2 = "90000000-0000-4000-8000-000000000002"
CLIENT_MESSAGE_MERCHANT_1 = "90000000-0000-4000-8000-000000000003"
CLIENT_MESSAGE_MERCHANT_2 = "90000000-0000-4000-8000-000000000004"

MEMORY_BUDGET_ID = "72000000-0000-4000-8000-000000000001"
MEMORY_CATEGORY_ID = "72000000-0000-4000-8000-000000000002"

ACTION_CUSTOMER_PRICE_DROP = "73000000-0000-4000-8000-000000000001"
ACTION_MERCHANT_LOW_STOCK = "73000000-0000-4000-8000-000000000002"
ACTION_SUPPRESSED_PRICE_DROP = "73000000-0000-4000-8000-000000000003"

MARKETING_PROMOTION_ID = "80000000-0000-4000-8000-000000000001"
MARKETING_CAMPAIGN_ID = "80000000-0000-4000-8000-000000000002"

CURRENCY = "CNY"
NOW = datetime.now(UTC).replace(microsecond=0)
SEED_WINDOW = NOW.date().isoformat()


def _ago(**kwargs: int) -> datetime:
    return NOW - timedelta(**kwargs)


def _later(**kwargs: int) -> datetime:
    return NOW + timedelta(**kwargs)


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


PRODUCT_VIEWED_AT = _ago(hours=2, minutes=50)
PRICE_CHANGED_AT = _ago(days=1)
INVENTORY_CHANGED_AT = _ago(hours=2)
ORDER_1_AT = _ago(days=8)
ORDER_2_AT = _ago(days=3)
ORDER_3_AT = _ago(days=1)
PROMOTION_START_AT = _ago(hours=12)
PROMOTION_END_AT = _later(days=5)
CAMPAIGN_END_AT = _later(days=14)
CONSENT_UPDATED_AT = _ago(days=11)

PRODUCT_SPECS: tuple[dict[str, Any], ...] = (
    {
        "id": PRODUCT_COFFEE_ID,
        "title": "拾光 Signature 意式半自动咖啡机",
        "category": "厨房电器",
        "description": "15 巴泵压与蒸汽棒，在家也能做出稳定浓缩和绵密奶泡；1.8L 水箱适合日常家庭使用。",
        "attributes": {
            "brand": "拾光",
            "pressureBar": 15,
            "steamWand": True,
            "waterTankMl": 1800,
            "color": "哑光黑",
        },
        "image": {
            "key": "products/coffee-machine.webp",
            "alt": "意式半自动咖啡机",
            "width": 682,
            "height": 512,
        },
        "variants": (
            {
                "id": VARIANT_COFFEE_ID,
                "sku": "SG-COF-001",
                "title": "哑光黑 · 15 巴",
                "attributes": {"color": "哑光黑", "pressureBar": 15},
                "price_minor": 159900,
                "available_qty": 4,
                "safety_stock": 5,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_WEBCAM_ID,
        "title": "拾光 Select 1080P 自动追踪摄像头",
        "category": "数码配件",
        "description": "1080P 高清画质与自动追踪，视频会议和直播都清晰稳定；内置双麦克风。",
        "attributes": {
            "brand": "拾光",
            "resolution": "1080P",
            "autoFraming": True,
            "microphone": True,
            "color": "黑色",
        },
        "image": {
            "key": "products/webcam.webp",
            "alt": "1080P 自动追踪摄像头",
            "width": 800,
            "height": 600,
        },
        "variants": (
            {
                "id": VARIANT_WEBCAM_ID,
                "sku": "SG-CAM-001",
                "title": "黑色 · 1080P",
                "attributes": {"color": "黑色", "resolution": "1080P"},
                "price_minor": 39900,
                "available_qty": 0,
                "safety_stock": 5,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_LAMP_ID,
        "title": "拾光 Select 无线充电护眼台灯",
        "category": "家居照明",
        "description": "无频闪护眼照明，支持无线充电，适合书桌与床头使用。",
        "attributes": {
            "brand": "拾光",
            "wirelessCharging": True,
            "colorTemperature": "3000K-5000K",
            "cri": "Ra95",
        },
        "image": {
            "key": "products/desk-lamp.webp",
            "alt": "无线充电护眼台灯",
            "width": 683,
            "height": 910,
        },
        "variants": (
            {
                "id": VARIANT_LAMP_WHITE_ID,
                "sku": "SG-LMP-001-WHT",
                "title": "暖光白",
                "attributes": {"color": "暖光白"},
                "price_minor": 26900,
                "available_qty": 18,
                "safety_stock": 5,
                "version": 2,
            },
            {
                "id": VARIANT_LAMP_BLACK_ID,
                "sku": "SG-LMP-001-BLK",
                "title": "曜石黑",
                "attributes": {"color": "曜石黑"},
                "price_minor": 27900,
                "available_qty": 2,
                "safety_stock": 5,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_BLOCKS_ID,
        "title": "拾光 Playroom 原木积木套装（54 片）",
        "category": "儿童玩具",
        "description": "54 片榉木积木，圆角打磨，适合亲子搭建和早期空间启蒙。",
        "attributes": {
            "brand": "拾光",
            "pieces": 54,
            "material": "榉木",
            "age": "3 岁以上",
        },
        "image": {
            "key": "products/wooden-blocks.webp",
            "alt": "原木积木套装",
            "width": 800,
            "height": 600,
        },
        "variants": (
            {
                "id": VARIANT_BLOCKS_ID,
                "sku": "SG-TOY-001",
                "title": "54 片原木色",
                "attributes": {"color": "原木色", "pieces": 54},
                "price_minor": 15900,
                "available_qty": 35,
                "safety_stock": 8,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_PUZZLE1000_ID,
        "title": "拾光 Playroom 国家公园拼图（1000 片）",
        "category": "拼图益智",
        "description": "1000 片国家公园主题拼图，适合周末专注放松，成品适合装裱。",
        "attributes": {
            "brand": "拾光",
            "pieces": 1000,
            "theme": "国家公园",
            "finishedSize": "68 × 48 cm",
        },
        "image": {
            "key": "products/national-parks-puzzle.webp",
            "alt": "国家公园主题拼图",
            "width": 800,
            "height": 600,
        },
        "variants": (
            {
                "id": VARIANT_PUZZLE1000_ID,
                "sku": "SG-PUZ-001",
                "title": "1000 片",
                "attributes": {"pieces": 1000, "theme": "国家公园"},
                "price_minor": 12900,
                "available_qty": 12,
                "safety_stock": 5,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_DOGBED_ID,
        "title": "拾光 Paws 记忆棉护脊狗床（大号）",
        "category": "宠物用品",
        "description": "高密度记忆棉支撑关节，可拆洗外套方便日常清洁；大号适合中大型犬。",
        "attributes": {
            "brand": "拾光",
            "size": "大号",
            "material": "记忆棉",
            "removableCover": True,
        },
        "image": {
            "key": "products/dog-bed.webp",
            "alt": "宠物记忆棉狗床",
            "width": 800,
            "height": 600,
        },
        "variants": (
            {
                "id": VARIANT_DOGBED_ID,
                "sku": "SG-PET-001-L",
                "title": "大号 · 灰色",
                "attributes": {"color": "灰色", "size": "大号"},
                "price_minor": 29900,
                "available_qty": 3,
                "safety_stock": 5,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_AQUARIUM_ID,
        "title": "拾光 Paws 桌面生态鱼缸入门套装",
        "category": "水族用品",
        "description": "包含鱼缸、过滤器和 LED 灯，入门即可布置桌面水景。",
        "attributes": {
            "brand": "拾光",
            "capacityGallon": 10,
            "includes": "鱼缸、过滤器、LED 灯",
        },
        "image": {
            "key": "products/aquarium-kit.webp",
            "alt": "桌面生态鱼缸",
            "width": 767,
            "height": 1023,
        },
        "variants": (
            {
                "id": VARIANT_AQUARIUM_ID,
                "sku": "SG-AQU-001",
                "title": "10 加仑入门套装",
                "attributes": {"capacityGallon": 10},
                "price_minor": 49900,
                "available_qty": 4,
                "safety_stock": 5,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_PUZZLE300_ID,
        "title": "拾光 Makers 草原拼图（300 片）",
        "category": "拼图益智",
        "description": "300 片草原主题拼图，难度适中，适合亲子共同完成。",
        "attributes": {
            "brand": "拾光",
            "pieces": 300,
            "theme": "草原",
            "finishedSize": "38 × 27 cm",
        },
        "image": {
            "key": "products/meadow-puzzle.webp",
            "alt": "草原主题拼图",
            "width": 800,
            "height": 600,
        },
        "variants": (
            {
                "id": VARIANT_PUZZLE300_ID,
                "sku": "SG-PUZ-002",
                "title": "300 片",
                "attributes": {"pieces": 300, "theme": "草原"},
                "price_minor": 7900,
                "available_qty": 25,
                "safety_stock": 5,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_POSTERS_ID,
        "title": "拾光 Playroom 太阳系科普海报套装（4 张）",
        "category": "儿童科普",
        "description": "4 张复古风格太阳系海报，适合儿童房和书房装饰，也能做天文启蒙。",
        "attributes": {
            "brand": "拾光",
            "count": 4,
            "theme": "太阳系",
            "size": "42 × 30 cm",
        },
        "image": {
            "key": "products/solar-posters.webp",
            "alt": "太阳系科普海报",
            "width": 765,
            "height": 1020,
        },
        "variants": (
            {
                "id": VARIANT_POSTERS_ID,
                "sku": "SG-DEC-001",
                "title": "4 张套装",
                "attributes": {"count": 4},
                "price_minor": 6900,
                "available_qty": 40,
                "safety_stock": 8,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_MONET_PRINT_ID,
        "title": "拾光 Gallery 莫奈《睡莲》装饰画",
        "category": "装饰画",
        "description": "莫奈晚年的《睡莲》以柔和笔触捕捉水面光影；无酸艺术纸微喷，适合客厅与书房。",
        "attributes": {
            "brand": "拾光",
            "collection": "Gallery",
            "artist": "Claude Monet",
            "artwork": "Water Lilies (Agapanthus)",
            "year": "c. 1915–26",
            "medium": "无酸艺术纸微喷",
            "frameIncluded": False,
            "orientation": "横向",
        },
        "image": {
            "key": "products/monet-water-lilies.webp",
            "alt": "莫奈《睡莲》装饰画",
            "width": 900,
            "height": 419,
        },
        "variants": (
            {
                "id": VARIANT_MONET_SMALL_ID,
                "sku": "SG-ART-001-S",
                "title": "30 × 40 cm · 无框",
                "attributes": {"size": "30 × 40 cm", "frame": "无框"},
                "price_minor": 12900,
                "available_qty": 20,
                "safety_stock": 5,
                "version": 1,
            },
            {
                "id": VARIANT_MONET_LARGE_ID,
                "sku": "SG-ART-001-L",
                "title": "50 × 70 cm · 无框",
                "attributes": {"size": "50 × 70 cm", "frame": "无框"},
                "price_minor": 19900,
                "available_qty": 6,
                "safety_stock": 3,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_VANGOGH_PRINT_ID,
        "title": "拾光 Gallery 梵高《两棵白杨树》装饰画",
        "category": "装饰画",
        "description": "《两棵白杨树》以明亮而流动的笔触描绘圣雷米近郊的景色；适合作为空间视觉焦点。",
        "attributes": {
            "brand": "拾光",
            "collection": "Gallery",
            "artist": "Vincent van Gogh",
            "artwork": "Two Poplars in the Alpilles near Saint-Rémy",
            "year": "1889",
            "medium": "无酸艺术纸微喷",
            "frameIncluded": False,
            "orientation": "竖向",
        },
        "image": {
            "key": "products/van-gogh-poplars.webp",
            "alt": "梵高《两棵白杨树》装饰画",
            "width": 673,
            "height": 900,
        },
        "variants": (
            {
                "id": VARIANT_VANGOGH_SMALL_ID,
                "sku": "SG-ART-002-S",
                "title": "30 × 40 cm · 无框",
                "attributes": {"size": "30 × 40 cm", "frame": "无框"},
                "price_minor": 13900,
                "available_qty": 16,
                "safety_stock": 5,
                "version": 1,
            },
            {
                "id": VARIANT_VANGOGH_LARGE_ID,
                "sku": "SG-ART-002-L",
                "title": "50 × 70 cm · 无框",
                "attributes": {"size": "50 × 70 cm", "frame": "无框"},
                "price_minor": 20900,
                "available_qty": 4,
                "safety_stock": 3,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_HOKUSAI_PRINT_ID,
        "title": "拾光 Gallery 葛饰北斋《凯风快晴》装饰画",
        "category": "装饰画",
        "description": "《富岳三十六景》中的“凯风快晴”以赤富士与盛夏积云构成明快画面，为空间添一份东方浮世绘气质。",
        "attributes": {
            "brand": "拾光",
            "collection": "Gallery",
            "artist": "Katsushika Hokusai",
            "artwork": "South Wind, Clear Sky",
            "year": "early 1830s",
            "medium": "无酸艺术纸微喷",
            "frameIncluded": False,
            "orientation": "横向",
        },
        "image": {
            "key": "products/hokusai-fuji.webp",
            "alt": "葛饰北斋《凯风快晴》装饰画",
            "width": 900,
            "height": 617,
        },
        "variants": (
            {
                "id": VARIANT_HOKUSAI_SMALL_ID,
                "sku": "SG-ART-003-S",
                "title": "30 × 40 cm · 无框",
                "attributes": {"size": "30 × 40 cm", "frame": "无框"},
                "price_minor": 11900,
                "available_qty": 24,
                "safety_stock": 5,
                "version": 1,
            },
            {
                "id": VARIANT_HOKUSAI_LARGE_ID,
                "sku": "SG-ART-003-L",
                "title": "50 × 70 cm · 无框",
                "attributes": {"size": "50 × 70 cm", "frame": "无框"},
                "price_minor": 18900,
                "available_qty": 10,
                "safety_stock": 4,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_WISTERIA_LAMP_ID,
        "title": "拾光 Select 紫藤花彩玻台灯",
        "category": "家居照明",
        "description": "紫藤花冠造型的彩色玻璃灯罩，点亮后呈现蓝紫与暖黄交织的光影，适合书房、卧室和玄关。",
        "attributes": {
            "brand": "拾光",
            "collection": "Select",
            "material": "彩色玻璃 · 金属灯座",
            "finish": "复古铜",
            "lightColor": "暖光",
            "heightCm": 43,
            "diameterCm": 27,
        },
        "image": {
            "key": "products/wisteria-lamp.webp",
            "alt": "紫藤花彩色玻璃台灯",
            "width": 688,
            "height": 900,
        },
        "variants": (
            {
                "id": VARIANT_WISTERIA_LAMP_ID,
                "sku": "SG-LMP-002",
                "title": "紫藤花 · 暖光",
                "attributes": {"color": "紫藤花", "lightColor": "暖光"},
                "price_minor": 89900,
                "available_qty": 6,
                "safety_stock": 3,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_CERAMIC_MUG_ID,
        "title": "拾光 Select 曜黑陶瓷马克杯",
        "category": "厨房器皿",
        "description": "曜黑釉面搭配横向刻线，握感厚实；420ml 容量适合咖啡、茶和日常饮水。",
        "attributes": {
            "brand": "拾光",
            "collection": "Select",
            "material": "陶瓷",
            "color": "曜黑",
            "capacityMl": 420,
            "dishwasherSafe": True,
        },
        "image": {
            "key": "products/ceramic-mug.webp",
            "alt": "曜黑陶瓷马克杯",
            "width": 900,
            "height": 723,
        },
        "variants": (
            {
                "id": VARIANT_CERAMIC_MUG_ID,
                "sku": "SG-MUG-001",
                "title": "曜黑 · 420ml",
                "attributes": {"color": "曜黑", "capacityMl": 420},
                "price_minor": 9900,
                "available_qty": 30,
                "safety_stock": 8,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_SILVER_COFFEE_POT_ID,
        "title": "拾光 Select 复古银质咖啡壶",
        "category": "厨房器具",
        "description": "壶身修长、手柄温润，复古银质外观适合手冲咖啡和下午茶，也可作为餐边柜摆件。",
        "attributes": {
            "brand": "拾光",
            "collection": "Select",
            "material": "银质外观 · 木质手柄",
            "capacityMl": 800,
            "style": "复古",
        },
        "image": {
            "key": "products/silver-coffee-pot.webp",
            "alt": "复古银质咖啡壶",
            "width": 790,
            "height": 900,
        },
        "variants": (
            {
                "id": VARIANT_SILVER_COFFEE_POT_ID,
                "sku": "SG-POT-001",
                "title": "复古银 · 800ml",
                "attributes": {"color": "复古银", "capacityMl": 800},
                "price_minor": 69900,
                "available_qty": 5,
                "safety_stock": 3,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_VELVET_CUSHION_ID,
        "title": "拾光 Select 波斯纹样丝绒抱枕套",
        "category": "家居软装",
        "description": "酒红底色配金色花纹，丝绒面料触感柔软；拉链开合，方便拆洗。",
        "attributes": {
            "brand": "拾光",
            "collection": "Select",
            "material": "丝绒",
            "pattern": "波斯纹样",
            "color": "酒红",
        },
        "image": {
            "key": "products/velvet-cushion.webp",
            "alt": "波斯纹样丝绒抱枕套",
            "width": 483,
            "height": 900,
        },
        "variants": (
            {
                "id": VARIANT_VELVET_CUSHION_SMALL_ID,
                "sku": "SG-CSH-001-45",
                "title": "45 × 45 cm",
                "attributes": {"size": "45 × 45 cm"},
                "price_minor": 15900,
                "available_qty": 14,
                "safety_stock": 4,
                "version": 1,
            },
            {
                "id": VARIANT_VELVET_CUSHION_LARGE_ID,
                "sku": "SG-CSH-001-55",
                "title": "55 × 55 cm",
                "attributes": {"size": "55 × 55 cm"},
                "price_minor": 18900,
                "available_qty": 6,
                "safety_stock": 3,
                "version": 1,
            },
        ),
    },
    {
        "id": PRODUCT_CELADON_VASE_ID,
        "title": "拾光 Select 青瓷双耳花瓶",
        "category": "家居装饰",
        "description": "青釉温润，双耳造型取自传统器形；适合插放干花与枝材，也可单独陈列。",
        "attributes": {
            "brand": "拾光",
            "collection": "Select",
            "material": "青瓷",
            "color": "青绿",
            "heightCm": 28,
        },
        "image": {
            "key": "products/celadon-vase.webp",
            "alt": "青瓷双耳花瓶",
            "width": 599,
            "height": 893,
        },
        "variants": (
            {
                "id": VARIANT_CELADON_VASE_ID,
                "sku": "SG-VAS-001",
                "title": "青瓷绿 · 高 28 cm",
                "attributes": {"color": "青瓷绿", "heightCm": 28},
                "price_minor": 26900,
                "available_qty": 9,
                "safety_stock": 4,
                "version": 1,
            },
        ),
    },
)

PRODUCTS_BY_ID = {spec["id"]: spec for spec in PRODUCT_SPECS}
VARIANTS_BY_PRODUCT = {
    (spec["id"], variant["id"]): variant
    for spec in PRODUCT_SPECS
    for variant in spec["variants"]
}
VARIANTS_BY_ID = {
    variant["id"]: variant for spec in PRODUCT_SPECS for variant in spec["variants"]
}


def _order_item(product_id: str, variant_id: str, quantity: int) -> dict[str, Any]:
    product = PRODUCTS_BY_ID[product_id]
    variant = VARIANTS_BY_PRODUCT[(product_id, variant_id)]
    unit_price = variant["price_minor"]
    return {
        "productId": product_id,
        "variantId": variant_id,
        "sku": variant["sku"],
        "productTitle": product["title"],
        "variantTitle": variant["title"],
        "imageKey": product["image"]["key"],
        "unitPriceMinor": unit_price,
        "quantity": quantity,
        "lineTotalMinor": unit_price * quantity,
        "currency": CURRENCY,
    }


def _order_1_items() -> list[dict[str, Any]]:
    return [
        _order_item(PRODUCT_LAMP_ID, VARIANT_LAMP_WHITE_ID, 1),
        _order_item(PRODUCT_BLOCKS_ID, VARIANT_BLOCKS_ID, 1),
    ]


def _order_2_items() -> list[dict[str, Any]]:
    return [
        _order_item(PRODUCT_DOGBED_ID, VARIANT_DOGBED_ID, 1),
        _order_item(PRODUCT_PUZZLE300_ID, VARIANT_PUZZLE300_ID, 1),
    ]


def _order_3_items() -> list[dict[str, Any]]:
    return [
        _order_item(PRODUCT_AQUARIUM_ID, VARIANT_AQUARIUM_ID, 1),
        _order_item(PRODUCT_POSTERS_ID, VARIANT_POSTERS_ID, 1),
    ]


def _order_row(
    order_id: str,
    customer_id: str,
    items: list[dict[str, Any]],
    created_at: datetime,
    idempotency_key: str,
) -> dict[str, Any]:
    subtotal = sum(item["lineTotalMinor"] for item in items)
    return {
        "id": order_id,
        "customer_id": customer_id,
        "merchant_id": MERCHANT_ID,
        "status": "CONFIRMED",
        "subtotal_minor": subtotal,
        "discount_minor": 0,
        "total_minor": subtotal,
        "currency": CURRENCY,
        "items": Jsonb(items),
        "idempotency_key": idempotency_key,
        "created_at": created_at,
        "confirmed_at": created_at,
        "cancelled_at": None,
        "updated_at": created_at,
    }


def _event_specs() -> list[dict[str, Any]]:
    order_2_items = _order_2_items()
    order_2_total = sum(item["lineTotalMinor"] for item in order_2_items)
    return [
        {
            "event_id": EVENT_PRODUCT_VIEWED_ID,
            "event_type": "behavior.event.recorded",
            "occurred_at": PRODUCT_VIEWED_AT,
            "merchant_id": MERCHANT_ID,
            "customer_id": DEMO_CUSTOMER_ID,
            "payload": {
                "sessionId": BEHAVIOR_SESSION_ID,
                "eventType": "product_viewed",
                "productId": PRODUCT_COFFEE_ID,
                "variantId": VARIANT_COFFEE_ID,
                "properties": {"source": "seed"},
                "occurredAt": _iso(PRODUCT_VIEWED_AT),
            },
        },
        {
            "event_id": EVENT_PRICE_CHANGED_ID,
            "event_type": "price.changed",
            "occurred_at": PRICE_CHANGED_AT,
            "merchant_id": MERCHANT_ID,
            "customer_id": None,
            "payload": {
                "variantId": VARIANT_COFFEE_ID,
                "merchantId": MERCHANT_ID,
                "oldPriceMinor": 169900,
                "newPriceMinor": 159900,
                "currency": CURRENCY,
                "occurredAt": _iso(PRICE_CHANGED_AT),
            },
        },
        {
            "event_id": EVENT_INVENTORY_CHANGED_ID,
            "event_type": "inventory.level.changed",
            "occurred_at": INVENTORY_CHANGED_AT,
            "merchant_id": MERCHANT_ID,
            "customer_id": None,
            "payload": {
                "variantId": VARIANT_COFFEE_ID,
                "merchantId": MERCHANT_ID,
                "availableQty": 4,
                "previousQty": 10,
                "safetyStock": 5,
                "reason": "ORDER_DEDUCTION",
                "occurredAt": _iso(INVENTORY_CHANGED_AT),
            },
        },
        {
            "event_id": EVENT_ORDER_PLACED_ID,
            "event_type": "order.placed",
            "occurred_at": ORDER_2_AT,
            "merchant_id": MERCHANT_ID,
            "customer_id": DEMO_CUSTOMER_ID,
            "payload": {
                "orderId": ORDER_2_ID,
                "customerId": DEMO_CUSTOMER_ID,
                "merchantId": MERCHANT_ID,
                "totalMinor": order_2_total,
                "currency": CURRENCY,
                "occurredAt": _iso(ORDER_2_AT),
            },
        },
        {
            "event_id": EVENT_PROMOTION_ACTIVATED_ID,
            "event_type": "promotion.activated",
            "occurred_at": PROMOTION_START_AT,
            "merchant_id": MERCHANT_ID,
            "customer_id": None,
            "payload": {
                "promotionId": MARKETING_PROMOTION_ID,
                "merchantId": MERCHANT_ID,
                "name": "周末满 300 减 30",
                "startsAt": _iso(PROMOTION_START_AT),
                "endsAt": _iso(PROMOTION_END_AT),
                "occurredAt": _iso(PROMOTION_START_AT),
            },
        },
        {
            "event_id": EVENT_CONSENT_UPDATED_ID,
            "event_type": "customer.consent.updated",
            "occurred_at": CONSENT_UPDATED_AT,
            "merchant_id": MERCHANT_ID,
            "customer_id": DEMO_CUSTOMER_ID,
            "payload": {
                "customerId": DEMO_CUSTOMER_ID,
                "purpose": "proactive_outreach",
                "channel": "in_app",
                "granted": True,
                "updatedAt": _iso(CONSENT_UPDATED_AT),
            },
        },
    ]


def _merchant_rows() -> list[dict[str, Any]]:
    policies = [
        {
            "type": "shipping",
            "title": "配送说明",
            "body": "标准配送 3-5 个工作日送达；订单满 199 元免运费。",
        },
        {
            "type": "returns",
            "title": "退换货政策",
            "body": "签收后 7 天内可申请无理由退换，商品需保持完好。",
        },
        {
            "type": "price_match",
            "title": "价格说明",
            "body": "商品价格和优惠以结算页为准。",
        },
    ]
    return [
        {
            "id": MERCHANT_ID,
            "name": "拾光优选生活馆",
            "timezone": "Asia/Shanghai",
            "currency": CURRENCY,
            "policies": Jsonb(policies),
            "created_at": _ago(days=60),
            "updated_at": _ago(days=5),
        }
    ]


def _customer_rows() -> list[dict[str, Any]]:
    return [
        {
            "id": DEMO_CUSTOMER_ID,
            "merchant_id": MERCHANT_ID,
            "display_name": "林小满",
            "locale": "zh-CN",
            "timezone": "Asia/Shanghai",
            "proactive_opt_in": True,
            "proactive_opt_in_updated_at": CONSENT_UPDATED_AT,
            "created_at": _ago(days=40),
            "updated_at": CONSENT_UPDATED_AT,
        },
        {
            "id": SECOND_CUSTOMER_ID,
            "merchant_id": MERCHANT_ID,
            "display_name": "周予安",
            "locale": "zh-CN",
            "timezone": "Asia/Shanghai",
            "proactive_opt_in": False,
            "proactive_opt_in_updated_at": None,
            "created_at": _ago(days=20),
            "updated_at": _ago(days=20),
        },
    ]


def _product_rows() -> list[dict[str, Any]]:
    return [
        {
            "id": spec["id"],
            "merchant_id": MERCHANT_ID,
            "title": spec["title"],
            "category": spec["category"],
            "description": spec["description"],
            "images": Jsonb([spec["image"]]),
            "attributes": Jsonb(spec["attributes"]),
            "status": "ACTIVE",
            "version": 1,
            "created_at": _ago(days=30),
            "updated_at": _ago(days=2),
        }
        for spec in PRODUCT_SPECS
    ]


def _variant_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for spec in PRODUCT_SPECS:
        for variant in spec["variants"]:
            updated_at = _ago(days=9) if variant["version"] > 1 else _ago(days=2)
            rows.append(
                {
                    "id": variant["id"],
                    "product_id": spec["id"],
                    "sku": variant["sku"],
                    "title": variant["title"],
                    "attributes": Jsonb(variant["attributes"]),
                    "price_minor": variant["price_minor"],
                    "currency": CURRENCY,
                    "available_qty": variant["available_qty"],
                    "safety_stock": variant["safety_stock"],
                    "status": "ACTIVE",
                    "version": variant["version"],
                    "created_at": _ago(days=30),
                    "updated_at": updated_at,
                }
            )
    return rows


def _commerce_rows() -> dict[str, list[dict[str, Any]]]:
    cart_item = {
        "id": CART_ITEM_ID,
        "customer_id": DEMO_CUSTOMER_ID,
        "merchant_id": MERCHANT_ID,
        "variant_id": VARIANT_COFFEE_ID,
        "quantity": 1,
        "created_at": _ago(hours=2),
        "updated_at": _ago(hours=1, minutes=55),
    }
    orders = [
        _order_row(
            ORDER_1_ID,
            DEMO_CUSTOMER_ID,
            _order_1_items(),
            ORDER_1_AT,
            "seed-order-0001",
        ),
        _order_row(
            ORDER_2_ID,
            DEMO_CUSTOMER_ID,
            _order_2_items(),
            ORDER_2_AT,
            "seed-order-0002",
        ),
        _order_row(
            ORDER_3_ID,
            SECOND_CUSTOMER_ID,
            _order_3_items(),
            ORDER_3_AT,
            "seed-order-0003",
        ),
    ]
    events: list[dict[str, Any]] = []
    for spec in _event_specs():
        occurred_at = spec["occurred_at"]
        published_at = occurred_at + timedelta(seconds=5)
        events.append(
            {
                "event_id": spec["event_id"],
                "event_type": spec["event_type"],
                "schema_version": 1,
                "occurred_at": occurred_at,
                "merchant_id": spec["merchant_id"],
                "customer_id": spec["customer_id"],
                "payload": Jsonb(spec["payload"]),
                "trace_id": None,
                "status": "PUBLISHED",
                "attempts": 1,
                "available_at": occurred_at,
                "published_at": published_at,
                "last_error": None,
                "created_at": occurred_at,
                "updated_at": published_at,
            }
        )
    staged_changed_at = _ago(days=9)
    return {
        "merchants": _merchant_rows(),
        "customers": _customer_rows(),
        "products": _product_rows(),
        "product_variants": _variant_rows(),
        "cart_items": [cart_item],
        "orders": orders,
        "events": events,
        "staged_changes": [
            {
                "id": CHANGE_RESTOCK_ID,
                "merchant_id": MERCHANT_ID,
                "change_type": "INVENTORY_ADJUST",
                "target_type": "PRODUCT_VARIANT",
                "target_id": VARIANT_COFFEE_ID,
                "proposed_payload": Jsonb({"availableQty": 20}),
                "rationale": "近 7 天咖啡机销量增长，当前库存低于安全库存，建议补货至 20 件。",
                "status": "PENDING",
                "requested_by_type": "AGENT",
                "requested_by_id": CONV_MERCHANT_ID,
                "idempotency_key": "seed-change-restock-coffee",
                "base_version": 1,
                "decided_by": None,
                "decided_at": None,
                "applied_at": None,
                "decision_note": None,
                "expires_at": _later(days=2),
                "created_at": _ago(minutes=45),
                "updated_at": _ago(minutes=45),
            },
            {
                "id": CHANGE_LAMP_PRICE_ID,
                "merchant_id": MERCHANT_ID,
                "change_type": "VARIANT_PRICE_UPDATE",
                "target_type": "PRODUCT_VARIANT",
                "target_id": VARIANT_LAMP_WHITE_ID,
                "proposed_payload": Jsonb({"priceMinor": 26900, "currency": CURRENCY}),
                "rationale": "台灯参与本周家居焕新活动，建议调整到 269 元。",
                "status": "APPLIED",
                "requested_by_type": "HUMAN",
                "requested_by_id": MERCHANT_ID,
                "idempotency_key": "seed-change-lamp-price",
                "base_version": 1,
                "decided_by": MERCHANT_ID,
                "decided_at": staged_changed_at,
                "applied_at": staged_changed_at,
                "decision_note": "同意，按活动价执行。",
                "expires_at": _ago(days=2),
                "created_at": _ago(days=10),
                "updated_at": staged_changed_at,
            },
        ],
        "marketing_items": [
            {
                "id": MARKETING_PROMOTION_ID,
                "merchant_id": MERCHANT_ID,
                "kind": "PROMOTION",
                "name": "周末满 300 减 30",
                "status": "ACTIVE",
                "starts_at": PROMOTION_START_AT,
                "ends_at": PROMOTION_END_AT,
                "rule": Jsonb(
                    {
                        "type": "FIXED_AMOUNT_OFF",
                        "amountOffMinor": 3000,
                        "minSubtotalMinor": 30000,
                    }
                ),
                "content": Jsonb(
                    {
                        "title": "周末满 300 减 30",
                        "description": "活动期间，单笔订单满 300 元立减 30 元。",
                    }
                ),
                "version": 1,
                "created_at": _ago(days=1),
                "updated_at": PROMOTION_START_AT,
            },
            {
                "id": MARKETING_CAMPAIGN_ID,
                "merchant_id": MERCHANT_ID,
                "kind": "CAMPAIGN",
                "name": "冬日焕新季",
                "status": "ACTIVE",
                "starts_at": PROMOTION_START_AT,
                "ends_at": CAMPAIGN_END_AT,
                "rule": Jsonb({}),
                "content": Jsonb(
                    {
                        "headline": "冬日焕新季",
                        "body": "精选家居与厨房好物，陪你过一个温暖的冬天。",
                        "ctaLabel": "去逛逛",
                    }
                ),
                "version": 1,
                "created_at": _ago(days=1),
                "updated_at": PROMOTION_START_AT,
            },
        ],
    }


def _assistant_message(
    message_id: str,
    conversation_id: str,
    parts: list[dict[str, Any]],
    created_at: datetime,
) -> dict[str, Any]:
    return {
        "id": message_id,
        "conversation_id": conversation_id,
        "role": "assistant",
        "parts": Jsonb(parts),
        "meta": Jsonb(
            {
                "provider": "anthropic",
                "model": "deepseek-v4.1-flash-1214",
                "finishReason": "stop",
                "seeded": True,
            }
        ),
        "client_message_id": None,
        "created_at": created_at,
    }


def _product_cards_part() -> dict[str, Any]:
    return {
        "type": "ui",
        "blockType": "product_cards",
        "payload": {
            "items": [
                {
                    "productId": PRODUCT_COFFEE_ID,
                    "variantId": VARIANT_COFFEE_ID,
                    "title": PRODUCTS_BY_ID[PRODUCT_COFFEE_ID]["title"],
                    "variantTitle": VARIANTS_BY_ID[VARIANT_COFFEE_ID]["title"],
                    "imageUrl": "/media/"
                    + PRODUCTS_BY_ID[PRODUCT_COFFEE_ID]["image"]["key"],
                    "priceMinor": VARIANTS_BY_ID[VARIANT_COFFEE_ID]["price_minor"],
                    "currency": CURRENCY,
                    "available": VARIANTS_BY_ID[VARIANT_COFFEE_ID]["available_qty"] > 0,
                    "reason": "带蒸汽棒，当前价格在预算内",
                }
            ]
        },
    }


def _conversation_rows() -> list[dict[str, Any]]:
    return [
        {
            "id": CONV_SHOPPING_ID,
            "channel": "shopping",
            "customer_id": DEMO_CUSTOMER_ID,
            "merchant_id": None,
            "title": "咖啡机选购",
            "status": "ACTIVE",
            "last_message_at": _ago(hours=1, minutes=55),
            "created_at": _ago(hours=3),
            "updated_at": _ago(hours=1, minutes=55),
        },
        {
            "id": CONV_MERCHANT_ID,
            "channel": "merchant",
            "customer_id": None,
            "merchant_id": MERCHANT_ID,
            "title": "本周库存与补货",
            "status": "ACTIVE",
            "last_message_at": _ago(minutes=45),
            "created_at": _ago(hours=2),
            "updated_at": _ago(minutes=45),
        },
    ]


def _message_rows() -> list[dict[str, Any]]:
    return [
        {
            "id": MESSAGE_SHOP_USER_1,
            "conversation_id": CONV_SHOPPING_ID,
            "role": "user",
            "parts": Jsonb(
                [
                    {
                        "type": "text",
                        "text": "想给家里添一台意式咖啡机，预算 2000 元以内，最好能打奶泡。",
                    }
                ]
            ),
            "meta": Jsonb({}),
            "client_message_id": CLIENT_MESSAGE_SHOP_1,
            "created_at": _ago(hours=3),
        },
        _assistant_message(
            MESSAGE_SHOP_ASSISTANT_1,
            CONV_SHOPPING_ID,
            [
                {
                    "type": "text",
                    "text": (
                        "可以看看「拾光 Signature 意式半自动咖啡机」：15 巴泵压、带蒸汽棒，"
                        "最近降价到 1,599 元，正好在你的预算内。"
                    ),
                },
                _product_cards_part(),
            ],
            _ago(hours=2, minutes=55),
        ),
        {
            "id": MESSAGE_SHOP_USER_2,
            "conversation_id": CONV_SHOPPING_ID,
            "role": "user",
            "parts": Jsonb([{"type": "text", "text": "先帮我加入购物车吧。"}]),
            "meta": Jsonb({}),
            "client_message_id": CLIENT_MESSAGE_SHOP_2,
            "created_at": _ago(hours=2),
        },
        _assistant_message(
            MESSAGE_SHOP_ASSISTANT_2,
            CONV_SHOPPING_ID,
            [{"type": "text", "text": "已经加入购物车了，随时可以继续比较或去结算。"}],
            _ago(hours=1, minutes=55),
        ),
        {
            "id": MESSAGE_MERCHANT_USER_1,
            "conversation_id": CONV_MERCHANT_ID,
            "role": "user",
            "parts": Jsonb(
                [{"type": "text", "text": "帮我看看最近有哪些商品需要补货？"}]
            ),
            "meta": Jsonb({}),
            "client_message_id": CLIENT_MESSAGE_MERCHANT_1,
            "created_at": _ago(hours=2),
        },
        _assistant_message(
            MESSAGE_MERCHANT_ASSISTANT_1,
            CONV_MERCHANT_ID,
            [
                {
                    "type": "text",
                    "text": (
                        "目前意式咖啡机库存 4 件、宠物狗床库存 3 件，都低于安全库存；"
                        "建议优先补货咖啡机。"
                    ),
                }
            ],
            _ago(hours=1),
        ),
        {
            "id": MESSAGE_MERCHANT_USER_2,
            "conversation_id": CONV_MERCHANT_ID,
            "role": "user",
            "parts": Jsonb(
                [{"type": "text", "text": "那就给咖啡机补 20 件，提交审批吧。"}]
            ),
            "meta": Jsonb({}),
            "client_message_id": CLIENT_MESSAGE_MERCHANT_2,
            "created_at": _ago(minutes=50),
        },
        _assistant_message(
            MESSAGE_MERCHANT_ASSISTANT_2,
            CONV_MERCHANT_ID,
            [
                {
                    "type": "text",
                    "text": "已生成补货建议：将咖啡机库存调整到 20 件，等待你在审批页确认。",
                }
            ],
            _ago(minutes=45),
        ),
    ]


def _memory_fact_rows() -> list[dict[str, Any]]:
    created_at = _ago(hours=1)
    return [
        {
            "id": MEMORY_BUDGET_ID,
            "subject_type": "CUSTOMER",
            "subject_id": DEMO_CUSTOMER_ID,
            "fact_key": "budget_max_minor",
            "value": Jsonb({"amountMinor": 200000, "currency": CURRENCY}),
            "confidence": Decimal("0.950"),
            "source_type": "MESSAGE",
            "source_id": MESSAGE_SHOP_USER_1,
            "status": "ACTIVE",
            "sensitivity": "LOW",
            "expires_at": None,
            "created_at": created_at,
            "updated_at": created_at,
        },
        {
            "id": MEMORY_CATEGORY_ID,
            "subject_type": "CUSTOMER",
            "subject_id": DEMO_CUSTOMER_ID,
            "fact_key": "preferred_category",
            "value": Jsonb({"category": "厨房电器"}),
            "confidence": Decimal("0.900"),
            "source_type": "MESSAGE",
            "source_id": MESSAGE_SHOP_USER_1,
            "status": "ACTIVE",
            "sensitivity": "LOW",
            "expires_at": None,
            "created_at": created_at,
            "updated_at": created_at,
        },
    ]


def _proactive_action_rows() -> list[dict[str, Any]]:
    price_drop_payload = {
        "productId": PRODUCT_COFFEE_ID,
        "variantId": VARIANT_COFFEE_ID,
        "oldPriceMinor": 169900,
        "newPriceMinor": 159900,
        "currency": CURRENCY,
    }
    return [
        {
            "id": ACTION_CUSTOMER_PRICE_DROP,
            "subject_type": "CUSTOMER",
            "subject_id": DEMO_CUSTOMER_ID,
            "trigger_type": "PRICE_DROP",
            "dedupe_key": (
                f"price_drop:{DEMO_CUSTOMER_ID}:{VARIANT_COFFEE_ID}:159900:{SEED_WINDOW}"
            ),
            "status": "DELIVERED",
            "title": "你关注的咖啡机降价了",
            "body": "购物车里的意式半自动咖啡机降价 100 元，现价 1,599 元。",
            "payload": Jsonb(price_drop_payload),
            "deep_link": f"/products/{PRODUCT_COFFEE_ID}",
            "policy_version": "v1",
            "reason": None,
            "scheduled_at": _ago(hours=2),
            "delivered_at": _ago(hours=1),
            "expires_at": _later(days=7),
            "created_at": _ago(hours=2),
            "updated_at": _ago(hours=1),
        },
        {
            "id": ACTION_MERCHANT_LOW_STOCK,
            "subject_type": "MERCHANT",
            "subject_id": MERCHANT_ID,
            "trigger_type": "LOW_STOCK",
            "dedupe_key": (
                f"low_stock:{MERCHANT_ID}:{VARIANT_COFFEE_ID}:4:{SEED_WINDOW}"
            ),
            "status": "DELIVERED",
            "title": "库存预警：意式咖啡机",
            "body": "当前库存 4 件，低于安全库存 5 件，建议补货。",
            "payload": Jsonb(
                {
                    "productId": PRODUCT_COFFEE_ID,
                    "variantId": VARIANT_COFFEE_ID,
                    "availableQty": 4,
                    "safetyStock": 5,
                }
            ),
            "deep_link": "/merchant/inventory",
            "policy_version": "v1",
            "reason": None,
            "scheduled_at": INVENTORY_CHANGED_AT,
            "delivered_at": INVENTORY_CHANGED_AT,
            "expires_at": _later(days=2),
            "created_at": INVENTORY_CHANGED_AT,
            "updated_at": INVENTORY_CHANGED_AT,
        },
        {
            "id": ACTION_SUPPRESSED_PRICE_DROP,
            "subject_type": "CUSTOMER",
            "subject_id": SECOND_CUSTOMER_ID,
            "trigger_type": "PRICE_DROP",
            "dedupe_key": (
                f"price_drop:{SECOND_CUSTOMER_ID}:{VARIANT_COFFEE_ID}:159900:{SEED_WINDOW}"
            ),
            "status": "SUPPRESSED",
            "title": "咖啡机降价提醒",
            "body": "你关注的意式半自动咖啡机降价 100 元。",
            "payload": Jsonb(price_drop_payload),
            "deep_link": f"/products/{PRODUCT_COFFEE_ID}",
            "policy_version": "v1",
            "reason": "CONSENT_MISSING",
            "scheduled_at": None,
            "delivered_at": None,
            "expires_at": _later(days=7),
            "created_at": _ago(hours=1),
            "updated_at": _ago(hours=1),
        },
    ]


def _agent_rows() -> dict[str, list[dict[str, Any]]]:
    processed: list[dict[str, Any]] = []
    for spec in _event_specs():
        processed.append(
            {
                "event_id": spec["event_id"],
                "event_type": spec["event_type"],
                "processed_at": spec["occurred_at"] + timedelta(seconds=6),
                "outcome": "PROCESSED",
            }
        )
    return {
        "conversations": _conversation_rows(),
        "messages": _message_rows(),
        "memory_facts": _memory_fact_rows(),
        "proactive_actions": _proactive_action_rows(),
        "processed_events": processed,
    }


def _insert_rows(cur: Any, table: str, rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0
    columns = list(rows[0])
    for row in rows:
        if list(row) != columns:
            raise ValueError(f"{table} 的种子行字段不一致")
    statement = sql.SQL(
        "INSERT INTO {} ({}) VALUES ({}) ON CONFLICT DO NOTHING"
    ).format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.Identifier(column) for column in columns),
        sql.SQL(", ").join(sql.SQL("%s") for _ in columns),
    )
    inserted = 0
    for row in rows:
        cur.execute(statement, [row[column] for column in columns])
        inserted += cur.rowcount
    return inserted


def _ensure_tables(cur: Any, expected: set[str], label: str) -> None:
    cur.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
    )
    existing = {row[0] for row in cur.fetchall()}
    missing = sorted(expected - existing)
    if missing:
        raise RuntimeError(f"{label} 库缺少表：{', '.join(missing)}；请先执行迁移。")


def _seed_database(
    connection: Any,
    *,
    label: str,
    tables: tuple[str, ...],
    expected: set[str],
    rows_by_table: dict[str, list[dict[str, Any]]],
) -> dict[str, int]:
    counts: dict[str, int] = {}
    with connection.cursor() as cur:
        _ensure_tables(cur, expected, label)
        for table in tables:
            counts[table] = _insert_rows(cur, table, rows_by_table[table])
    connection.commit()
    return counts


def _check_images() -> list[str]:
    missing: list[str] = []
    for spec in PRODUCT_SPECS:
        image_path = IMAGE_DIR / spec["image"]["key"].removeprefix("products/")
        if not image_path.is_file():
            missing.append(str(image_path.relative_to(PROJECT_ROOT)))
    return missing


def _print_counts(title: str, counts: dict[str, int]) -> None:
    print(title)
    for table, inserted in counts.items():
        print(f"  {table}: +{inserted}")


def _password_from_environment_or_prompt(user: str) -> str | None:
    if "PGPASSWORD" in os.environ:
        return os.environ["PGPASSWORD"]
    if not sys.stdin.isatty():
        return None
    return getpass.getpass(f"PostgreSQL 用户 {user} 的密码（输入不会回显）：")


def _connect(
    *,
    host: str,
    port: int,
    user: str,
    password: str,
    database: str,
) -> psycopg.Connection:
    return psycopg.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        dbname=database,
        connect_timeout=5,
        application_name="commerce_demo_seed",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host",
        default=os.environ.get("PGHOST", "localhost"),
        help="PostgreSQL 主机或 socket 目录，默认 localhost",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PGPORT", "5432")),
        help="PostgreSQL 端口，默认 5432",
    )
    parser.add_argument(
        "--user",
        default=os.environ.get("PGUSER", "postgres"),
        help="PostgreSQL 用户，默认 postgres",
    )
    parser.add_argument("--commerce-db", default="commerce", help="commerce 数据库名")
    parser.add_argument("--agent-db", default="agent", help="agent 数据库名")
    args = parser.parse_args()

    password = _password_from_environment_or_prompt(args.user)
    if password is None:
        print(
            "未设置 PGPASSWORD，且当前不是交互式终端，无法询问数据库密码。",
            file=sys.stderr,
        )
        return 2

    missing_images = _check_images()
    if missing_images:
        print(
            "以下商品图片文件不存在，数据库仍会写入图片 key："
            + "、".join(missing_images),
            file=sys.stderr,
        )

    try:
        with _connect(
            host=args.host,
            port=args.port,
            user=args.user,
            password=password,
            database=args.commerce_db,
        ) as connection:
            commerce_counts = _seed_database(
                connection,
                label="commerce",
                tables=(
                    "merchants",
                    "customers",
                    "products",
                    "product_variants",
                    "cart_items",
                    "orders",
                    "events",
                    "staged_changes",
                    "marketing_items",
                ),
                expected=EXPECTED_COMMERCE_TABLES,
                rows_by_table=_commerce_rows(),
            )
        with _connect(
            host=args.host,
            port=args.port,
            user=args.user,
            password=password,
            database=args.agent_db,
        ) as connection:
            agent_counts = _seed_database(
                connection,
                label="agent",
                tables=(
                    "conversations",
                    "messages",
                    "memory_facts",
                    "proactive_actions",
                    "processed_events",
                ),
                expected=EXPECTED_AGENT_TABLES,
                rows_by_table=_agent_rows(),
            )
    except (psycopg.Error, RuntimeError, ValueError) as exc:
        print(f"演示数据加载失败：{exc}", file=sys.stderr)
        return 1

    _print_counts("commerce 库新增行：", commerce_counts)
    _print_counts("agent 库新增行：", agent_counts)
    if not missing_images:
        print(f"图片文件检查通过：{len(PRODUCT_SPECS)} 张。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
