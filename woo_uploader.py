"""
WooCommerce 上传模块
扫描本地采集的淘宝商品数据，编辑后批量上传到 WooCommerce 站点。

依赖: requests, PIL, tkinter, alibabacloud-alimt20181012 (翻译)
作者: WorkBuddy
"""

import os
import re
import json
import time
import base64
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageTk
import requests
import urllib3

# 关闭 HTTPS 未验证警告
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


# ════════════════════════════════════════════════════════════
# 数据层：扫描和解析淘宝采集数据
# ════════════════════════════════════════════════════════════

TAOBAO_DATA_DIR = os.path.join(str(Path.home()), "Downloads", "Taobao_Data")


def scan_taobao_products(base_dir=None):
    """扫描 Taobao_Data 目录，返回商品列表。

    每个商品返回 dict:
      folder:       文件夹路径
      folder_name:  文件夹名
      item_id:      淘宝商品ID
      title_cn:     中文标题
      info_path:    info.txt 路径
      attributes:   dict 属性参数
      main_images:  list 主图路径
      desc_images:  list 详情图路径
      sku_images:   list SKU图路径 (带英文标签的优先)
      sku_names:    list of (cn_name, img_file, en_name)
      has_video:    bool
      video_files:  list 视频路径
      upload_status: str "pending" / "uploaded" / "failed"
      upload_id:    int WooCommerce 商品ID (上传后填充)
    """
    if base_dir is None:
        base_dir = TAOBAO_DATA_DIR

    products = []
    if not os.path.isdir(base_dir):
        return products

    for name in sorted(os.listdir(base_dir)):
        if name.startswith(".") or name.startswith("阿里巴巴"):
            continue
        folder = os.path.join(base_dir, name)
        if not os.path.isdir(folder):
            continue

        prod = parse_product_folder(folder)
        if prod:
            products.append(prod)

    # 默认按文件夹修改时间倒序（最新在前）
    products.sort(key=lambda p: p.get("created_time", ""), reverse=True)

    return products


def parse_product_folder(folder):
    """解析单个商品文件夹。"""
    folder_name = os.path.basename(folder)

    # 从文件夹名提取商品ID和标题: "903369885620_中文标题"
    parts = folder_name.split("_", 1)
    if len(parts) < 2:
        return None
    item_id = parts[0]
    title_cn = parts[1]

    # 如果标题包含"阿里巴巴集团 身份验证"，跳过
    if "阿里巴巴" in title_cn or "身份验证" in title_cn:
        return None

    info_path = os.path.join(folder, "info.txt")
    attributes = {}
    if os.path.exists(info_path):
        attributes = parse_info_txt(info_path)

    # 扫描图片
    images_dir = os.path.join(folder, "images")
    main_images = []
    desc_images = []
    sku_images = []
    sku_names = []

    if os.path.isdir(images_dir):
        for fname in sorted(os.listdir(images_dir)):
            fpath = os.path.join(images_dir, fname)
            if not os.path.isfile(fpath):
                continue
            if fname.startswith("main_") and fname.endswith((".jpg", ".jpeg", ".png", ".webp")):
                main_images.append(fpath)
            elif fname.startswith("desc_") and fname.endswith((".jpg", ".jpeg", ".png", ".webp")):
                desc_images.append(fpath)

        # SKU 目录
        sku_dir = os.path.join(images_dir, "sku")
        if os.path.isdir(sku_dir):
            # 解析 sku_names.txt
            names_path = os.path.join(sku_dir, "sku_names.txt")
            if os.path.exists(names_path):
                sku_names = parse_sku_names(names_path)
            # 收集 SKU 图片（优先带 _en 后缀的）
            for fname in sorted(os.listdir(sku_dir)):
                if fname == "sku_names.txt":
                    continue
                if fname.endswith("_en.jpg") or fname.endswith("_en.png"):
                    sku_images.append(os.path.join(sku_dir, fname))

    # 视频
    video_files = []
    for fname in sorted(os.listdir(folder)):
        if fname.endswith((".mp4", ".webm", ".mov")):
            video_files.append(os.path.join(folder, fname))

    return {
        "folder": folder,
        "folder_name": folder_name,
        "item_id": item_id,
        "title_cn": title_cn,
        "info_path": info_path,
        "attributes": attributes,
        "main_images": main_images,
        "desc_images": desc_images,
        "sku_images": sku_images,
        "sku_names": sku_names,
        "has_video": len(video_files) > 0,
        "video_files": video_files,
        "upload_status": "pending",
        "upload_id": None,
        # 编辑字段（用户可修改）
        "title_en": "",
        "price": "",
        "category_id": None,
        "category_name": "",
        "short_desc": "",
        "status": "draft",
        # 文件夹生成时间
        "created_time": datetime.fromtimestamp(os.path.getmtime(folder)).strftime("%Y-%m-%d %H:%M"),
    }


def parse_info_txt(path):
    """解析 info.txt，返回属性 dict。"""
    attrs = {}
    try:
        with open(path, encoding="utf-8") as f:
            content = f.read()
        # 找到 "=== 核心属性参数 ===" 之后的内容
        if "=== 核心属性参数 ===" in content:
            content = content.split("=== 核心属性参数 ===")[1].strip()
        for line in content.strip().split("\n"):
            line = line.strip()
            if not line:
                continue
            if "：" in line:
                k, v = line.split("：", 1)
                attrs[k.strip()] = v.strip()
            elif ":" in line:
                k, v = line.split(":", 1)
                attrs[k.strip()] = v.strip()
    except Exception:
        pass
    return attrs


def parse_sku_names(path):
    """解析 sku_names.txt。

    格式: 中文名|图片文件名|英文名,
    返回 list of (cn_name, img_file, en_name)
    """
    results = []
    try:
        with open(path, encoding="utf-8") as f:
            content = f.read().strip()
        # 每行一条，以逗号结尾
        for line in content.split("\n"):
            line = line.strip().rstrip(",").strip()
            if not line:
                continue
            parts = line.split("|")
            if len(parts) >= 3:
                results.append((parts[0].strip(), parts[1].strip(), parts[2].strip()))
            elif len(parts) == 2:
                results.append((parts[0].strip(), parts[1].strip(), ""))
    except Exception:
        pass
    return results


def generate_short_description(attributes, title_cn):
    """从属性参数自动生成英文简短描述。"""
    # 关键属性映射
    attr_map = {
        "材质": "Material",
        "链子材质": "Chain Material",
        "颜色": "Color",
        "颜色分类": "Color Options",
        "品牌": "Brand",
        "风格": "Style",
        "适用人群": "Suitable for",
        "成色": "Condition",
        "吊坠大小": "Pendant Size",
        "链子样式": "Chain Style",
        "包装方式": "Packaging",
        "IP": "Theme",
        "上市时间": "Release Date",
    }

    lines = []
    for cn_key, en_key in attr_map.items():
        if cn_key in attributes and attributes[cn_key]:
            val = attributes[cn_key]
            # 颜色分类如果太长，截断
            if cn_key == "颜色分类" and len(val) > 100:
                val = val.split(",")[0] + " and more..."
            lines.append(f"<strong>{en_key}:</strong> {val}")

    if lines:
        return "<p>" + "<br/>\n".join(lines) + "</p>"
    return f"<p>Authentic Tibetan spiritual jewelry: {title_cn}</p>"


# ════════════════════════════════════════════════════════════
# 翻译层：使用公共 translator 模块
# ════════════════════════════════════════════════════════════

from translator import translate_text, translate_batch


# ════════════════════════════════════════════════════════════
# SSH 图片上传器（通过 SCP + WP-CLI 上传图片到媒体库）
# ════════════════════════════════════════════════════════════

# SSH 连接配置（从 config.json 读取）
def _load_ssh_config():
    cfg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, encoding="utf-8") as f:
                cfg = json.load(f)
            ssh = cfg.get("ssh", {})
            return ssh.get("host", ""), ssh.get("user", ""), ssh.get("wp_path", "")
        except Exception:
            pass
    return "", "", ""

SSH_HOST, SSH_USER, WP_PATH = _load_ssh_config()
SSH_OPTS = ["-o", "StrictHostKeyChecking=accept-new"]


class SSHImageUploader:
    """通过 SSH + WP-CLI 上传图片到 WordPress 媒体库。"""

    def __init__(self):
        self.temp_dir = "/tmp/woo_upload_imgs"
        os.makedirs(self.temp_dir, exist_ok=True)

    def upload_image(self, local_path):
        """上传图片，返回 (attachment_id, source_url) 或 None。

        流程:
        1. SCP 上传图片到服务器 /tmp
        2. WP-CLI sideload 到媒体库
        3. 获取 attachment ID 和 URL
        4. 清理临时文件
        """
        if not os.path.exists(local_path):
            return None

        if not SSH_HOST or not SSH_USER:
            print("[SSH] config.json 中未配置 ssh.host/ssh.user，跳过上传")
            return None

        filename = os.path.basename(local_path)
        # 确保文件名安全（只保留 ASCII + 数字 + 下划线 + 点）
        safe_name = re.sub(r'[^a-zA-Z0-9._-]', '_', filename)
        if not safe_name:
            safe_name = f"img_{int(time.time())}.jpg"

        remote_temp = f"/tmp/{safe_name}"

        try:
            # 1. SCP 上传到服务器
            scp_cmd = [
                "scp", *SSH_OPTS,
                local_path,
                f"{SSH_USER}@{SSH_HOST}:{remote_temp}"
            ]
            result = subprocess.run(scp_cmd, capture_output=True, text=True, timeout=60)
            if result.returncode != 0:
                print(f"  SCP 失败 {filename}: {result.stderr[:200]}")
                return None

            # 2. WP-CLI sideload 并获取 attachment ID
            wp_cmd = (
                f"cd {WP_PATH} && "
                f"wp --allow-root media import {remote_temp} --porcelain 2>&1"
            )
            ssh_cmd = [
                "ssh", *SSH_OPTS,
                f"{SSH_USER}@{SSH_HOST}",
                wp_cmd
            ]
            result = subprocess.run(ssh_cmd, capture_output=True, text=True, timeout=30)
            output = result.stdout.strip()

            if result.returncode != 0 or not output:
                print(f"  WP-CLI 导入失败 {filename}: {result.stderr[:200]}")
                # 清理远程临时文件
                subprocess.run(
                    ["ssh", *SSH_OPTS,
                     f"{SSH_USER}@{SSH_HOST}", f"rm -f {remote_temp}"],
                    capture_output=True, timeout=10
                )
                return None

            # WP-CLI --porcelain 输出格式: attachment_id  url
            lines = output.strip().split("\n")
            first_line = lines[0].strip()
            parts = first_line.split()

            attachment_id = None
            source_url = None

            if len(parts) >= 2:
                attachment_id = int(parts[0])
                source_url = parts[1]
            elif len(parts) == 1:
                # 只有 ID，需要获取 URL
                attachment_id = int(parts[0])
                url_cmd = (
                    f"cd {WP_PATH} && "
                    f"wp --allow-root post get {attachment_id} --field=guid 2>&1"
                )
                url_result = subprocess.run(
                    ["ssh", *SSH_OPTS,
                     f"{SSH_USER}@{SSH_HOST}", url_cmd],
                    capture_output=True, text=True, timeout=15
                )
                source_url = url_result.stdout.strip()

            # 3. 清理远程临时文件
            subprocess.run(
                ["ssh", "-o", "StrictHostKeyChecking=no",
                 f"{SSH_USER}@{SSH_HOST}", f"rm -f {remote_temp}"],
                capture_output=True, timeout=10
            )

            if attachment_id and source_url:
                return attachment_id, source_url
            return None

        except Exception as e:
            print(f"  SSH 上传异常 {filename}: {e}")
            return None


# ════════════════════════════════════════════════════════════
# API 层：WooCommerce REST API 客户端
# ════════════════════════════════════════════════════════════

class WooCommerceClient:
    """WooCommerce REST API 客户端。"""

    # 通用请求头，避免被 Mod_Security 拦截
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

    def __init__(self, config):
        wc = config.get("woocommerce", {})
        self.base_url = wc.get("url", "").rstrip("/")
        self.auth = (
            wc.get("consumer_key", ""),
            wc.get("consumer_secret", "")
        )
        self.api_base = f"{self.base_url}/wp-json/wc/v3"
        self.wp_api_base = f"{self.base_url}/wp-json/wp/v2"
        self.image_uploader = SSHImageUploader()

    def test_connection(self):
        """测试连接，返回 (success, message)。"""
        try:
            resp = requests.get(
                f"{self.api_base}/system_status",
                auth=self.auth,
                headers=self.HEADERS,
                timeout=15,
                verify=False
            )
            if resp.status_code == 200:
                data = resp.json()
                wc_ver = data.get("environment", {}).get("version", "?")
                return True, f"Connected (WC {wc_ver})"
            return False, f"HTTP {resp.status_code}: {resp.text[:200]}"
        except Exception as e:
            return False, str(e)

    def get_categories(self):
        """获取所有商品分类。"""
        categories = []
        page = 1
        while True:
            resp = requests.get(
                f"{self.api_base}/products/categories",
                auth=self.auth,
                headers=self.HEADERS,
                params={"per_page": 100, "page": page},
                timeout=15,
                verify=False
            )
            if resp.status_code != 200:
                break
            data = resp.json()
            if not data:
                break
            categories.extend(data)
            page += 1
        return categories

    def upload_image(self, image_path):
        """上传图片到 WordPress 媒体库（通过 SSH + WP-CLI），返回 (media_id, source_url) 或 None。"""
        return self.image_uploader.upload_image(image_path)

    def create_product(self, product_data):
        """创建商品，返回 (success, product_id_or_error)。"""
        try:
            resp = requests.post(
                f"{self.api_base}/products",
                auth=self.auth,
                json=product_data,
                headers=self.HEADERS,
                timeout=60,
                verify=False
            )
            if resp.status_code in (200, 201):
                data = resp.json()
                return True, data.get("id")
            return False, f"HTTP {resp.status_code}: {resp.text[:300]}"
        except Exception as e:
            return False, str(e)


def build_product_payload(product, image_ids=None):
    """将本地商品数据构建为 WooCommerce API 的 payload。

    image_ids: list of (media_id, source_url) 按顺序 [main, desc1, desc2, ...]
    """
    images = []
    if image_ids:
        for idx, (media_id, src_url) in enumerate(image_ids):
            images.append({
                "id": media_id,
                "src": src_url,
                "position": idx,
            })

    categories = []
    if product.get("category_id"):
        categories.append({"id": product["category_id"]})

    payload = {
        "name": product.get("title_en") or product.get("title_cn", "Untitled"),
        "type": "simple",
        "regular_price": str(product.get("price", "0")),
        "description": build_description_html(product),
        "short_description": product.get("short_desc", ""),
        "status": product.get("status", "draft"),
        "categories": categories,
        "images": images,
    }

    # SKU 信息作为属性
    if product.get("sku_names"):
        attr_options = [en_name for _, _, en_name in product["sku_names"] if en_name]
        if attr_options:
            payload["attributes"] = [{
                "name": "Style",
                "position": 0,
                "visible": True,
                "variation": False,
                "options": attr_options,
            }]

    return payload


def build_description_html(product):
    """构建商品描述 HTML。"""
    parts = []

    # 标题
    title_en = product.get("title_en", "")
    title_cn = product.get("title_cn", "")
    if title_en:
        parts.append(f"<h2>{title_en}</h2>")
    if title_cn:
        parts.append(f"<p><em>Original: {title_cn}</em></p>")

    # 属性表格
    attrs = product.get("attributes", {})
    if attrs:
        parts.append("<h3>Product Details</h3><ul>")
        attr_map = {
            "材质": "Material",
            "链子材质": "Chain Material",
            "颜色": "Color",
            "品牌": "Brand",
            "风格": "Style",
            "适用人群": "Suitable for",
            "成色": "Condition",
            "吊坠大小": "Pendant Size",
            "包装方式": "Packaging",
            "IP": "Theme",
        }
        for cn, en in attr_map.items():
            if cn in attrs and attrs[cn]:
                parts.append(f"<li><strong>{en}:</strong> {attrs[cn]}</li>")
        parts.append("</ul>")

    # SKU 选项
    sku_names = product.get("sku_names", [])
    if sku_names:
        parts.append("<h3>Available Styles</h3><ul>")
        for cn, _, en in sku_names:
            label = en if en else cn
            parts.append(f"<li>{label}</li>")
        parts.append("</ul>")

    # 详情图说明
    if product.get("desc_images"):
        parts.append("<p><em>Detailed product images are shown in the gallery above.</em></p>")

    return "\n".join(parts)


# ════════════════════════════════════════════════════════════
# GUI 层：上传窗口
# ════════════════════════════════════════════════════════════

class WooUploaderWindow:
    """WooCommerce 上传窗口（Toplevel）。"""

    def __init__(self, parent):
        self.parent = parent
        self.config = self._load_config()

        self.win = tk.Toplevel(parent)
        self.win.title("Upload to WooCommerce")
        self.win.geometry("1200x750")
        self.win.transient(parent)

        self.products = []
        self.categories = []
        self.wc_client = None
        self.selected_index = None
        self._image_refs = []  # 防止图片被 GC
        self.sort_descending = True  # 默认时间倒序
        self._resize_col = None      # 列宽拖动状态
        self._resize_start_x = None
        self._potential_col = None   # 鼠标悬停在分隔线上时缓存的目标列

        self._build_ui()
        self._init_wc_client()

    def _load_config(self):
        cfg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
        if os.path.exists(cfg_path):
            try:
                with open(cfg_path, encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                print(f"[woo_uploader] 配置加载失败: {e}")
        return {}

    def _init_wc_client(self):
        """初始化 WC 客户端并获取分类。"""
        wc_cfg = self.config.get("woocommerce", {})
        if not wc_cfg.get("url"):
            messagebox.showwarning("Config", "WooCommerce config not found in config.json")
            return

        self.wc_client = WooCommerceClient(self.config)

        # 后台测试连接和获取分类
        def _bg():
            ok, msg = self.wc_client.test_connection()
            self.win.after(0, lambda: self._on_connection_tested(ok, msg))

        threading.Thread(target=_bg, daemon=True).start()

    def _on_connection_tested(self, ok, msg):
        if ok:
            self.status_label.config(text=f"WooCommerce: {msg}", fg="green")
            # 获取分类
            def _fetch_cats():
                cats = self.wc_client.get_categories()
                self.win.after(0, lambda: self._on_categories_loaded(cats))

            threading.Thread(target=_fetch_cats, daemon=True).start()
        else:
            self.status_label.config(text=f"Connection failed: {msg}", fg="red")
            messagebox.showerror("Connection Error", msg)

    def _on_categories_loaded(self, cats):
        self.categories = cats
        cat_names = [f"{c['name']} ({c['count']})" for c in cats]
        if hasattr(self, "cat_combo"):
            self.cat_combo["values"] = cat_names
            if cat_names:
                self.cat_combo.current(0)

    def _build_ui(self):
        # ── 顶部状态栏 ──
        top = tk.Frame(self.win, bg="#f0f0f0")
        top.pack(fill="x", side="top")
        self.status_label = tk.Label(top, text="Connecting to WooCommerce...", font=("Arial", 11), fg="#555", bg="#f0f0f0")
        self.status_label.pack(side="left", padx=12, pady=6)

        tk.Button(top, text="Scan Products", command=self._scan_products,
                  font=("Arial", 11), padx=10).pack(side="right", padx=8, pady=4)

        # ── 主体：左列表 + 右编辑（可拖动分割线调整宽度）──
        body = tk.PanedWindow(self.win, orient="horizontal", sashrelief="raised", sashwidth=5, bg="#ddd")
        body.pack(fill="both", expand=True, padx=8, pady=4)

        # 左侧商品列表
        left = tk.Frame(body, width=480)
        body.add(left, minsize=250)
        # PanedWindow 默认 stretch="always"，无需特殊设置

        # 标题栏：标签 + 排序按钮
        sort_frame = tk.Frame(left)
        sort_frame.pack(fill="x", pady=(4, 2))

        tk.Label(sort_frame, text="Scanned Products", font=("Arial", 12, "bold")).pack(side="left")
        self.sort_btn = tk.Button(sort_frame, text="↓ Newest", command=self._toggle_sort,
                                   font=("Arial", 9), padx=6, relief="groove", borderwidth=1)
        self.sort_btn.pack(side="right")

        list_frame = tk.Frame(left)
        list_frame.pack(fill="both", expand=True)

        self.product_tree = ttk.Treeview(list_frame, columns=("no", "product", "time", "status", "price"), show="headings", height=20)
        self.product_tree.heading("no", text="#")
        self.product_tree.heading("product", text="Product")
        self.product_tree.heading("time", text="Generated")
        self.product_tree.heading("status", text="St")
        self.product_tree.heading("price", text="Price")
        self.product_tree.column("no", width=30, anchor="center")
        self.product_tree.column("product", width=195)
        self.product_tree.column("time", width=105, anchor="center")
        self.product_tree.column("status", width=32, anchor="center")
        self.product_tree.column("price", width=50, anchor="e")

        vsb = ttk.Scrollbar(list_frame, orient="vertical", command=self.product_tree.yview)
        self.product_tree.configure(yscrollcommand=vsb.set)
        self.product_tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self.product_tree.bind("<<TreeviewSelect>>", self._on_product_select)

        # 列宽拖动调整 + 光标切换（不绑定 ButtonPress，避免拦截行选择）
        self.product_tree.bind("<B1-Motion>", self._on_col_resize_move)
        self.product_tree.bind("<ButtonRelease-1>", self._on_col_resize_end)
        self.product_tree.bind("<Motion>", self._on_col_resize_cursor)

        # 右侧编辑区
        right = tk.Frame(body)
        body.add(right, minsize=350)

        self._build_edit_panel(right)

        # ── 底部操作栏 ──
        bottom = tk.Frame(self.win, bg="#f0f0f0")
        bottom.pack(fill="x", side="bottom")

        self.progress = ttk.Progressbar(bottom, mode="determinate", length=400)
        self.progress.pack(side="left", padx=12, pady=8, fill="x", expand=True)

        self.progress_label = tk.Label(bottom, text="", font=("Arial", 10), bg="#f0f0f0")
        self.progress_label.pack(side="left", padx=4)

        tk.Button(bottom, text="Auto Translate All", command=self._auto_translate_all,
                  font=("Arial", 11), padx=10, bg="#e8f0fe").pack(side="right", padx=4, pady=6)

        tk.Button(bottom, text="Upload Selected", command=self._upload_selected,
                  font=("Arial", 12, "bold"), padx=14, pady=6,
                  bg="#4CAF50", fg="white").pack(side="right", padx=4)

    # ── 列宽拖动调整 ──

    def _on_col_resize_cursor(self, event):
        """鼠标移动到列分隔线时切换光标，并缓存目标列。"""
        region = self.product_tree.identify_region(event.x, event.y)
        if region == "separator":
            self.product_tree.config(cursor="sb_h_double_arrow")
            self._potential_col = self.product_tree.identify_column(event.x)
        else:
            self.product_tree.config(cursor="")
            self._potential_col = None

    def _on_col_resize_move(self, event):
        """B1-Motion：检测到分隔线拖动时开始调整列宽。"""
        if self._resize_col is None and self._potential_col:
            # 开始拖动
            self._resize_col = self._potential_col
            self._resize_start_x = event.x
            self._resize_start_width = self.product_tree.column(self._resize_col, 'width')
        if self._resize_col:
            delta = event.x - self._resize_start_x
            new_width = max(18, self._resize_start_width + delta)
            self.product_tree.column(self._resize_col, width=new_width)

    def _on_col_resize_end(self, event):
        """松开鼠标结束拖动。"""
        self._resize_col = None
        self._resize_start_x = None
        self._potential_col = None

    # ── 右侧编辑面板 ──

    def _build_edit_panel(self, parent):
        """构建右侧编辑面板。"""
        panel = tk.Frame(parent)
        panel.pack(fill="both", expand=True)

        # 滚动容器
        canvas = tk.Canvas(panel, highlightthickness=0)
        vsb = ttk.Scrollbar(panel, orient="vertical", command=canvas.yview)
        self.edit_scroll_frame = tk.Frame(canvas)
        self.edit_scroll_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        canvas.create_window((0, 0), window=self.edit_scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=vsb.set)

        canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        # 鼠标滚轮
        def _on_wheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        canvas.bind_all("<MouseWheel>", _on_wheel)

        self.edit_canvas = canvas
        self._edit_fields = {}

        f = self.edit_scroll_frame
        row = 0

        # 提示
        tk.Label(f, text="(Select a product from the left to edit)", font=("Arial", 12), fg="#999").grid(
            row=row, column=0, columnspan=2, padx=12, pady=40, sticky="w")

    def _clear_edit_panel(self):
        for w in self.edit_scroll_frame.winfo_children():
            w.destroy()
        self._image_refs = []

    def _on_product_select(self, event):
        sel = self.product_tree.selection()
        if not sel:
            return
        item = sel[0]
        idx = int(self.product_tree.item(item, "tags")[0]) if self.product_tree.item(item, "tags") else None
        if idx is None:
            return
        self.selected_index = idx
        self._show_edit_form(idx)

    def _show_edit_form(self, idx):
        """显示编辑表单。"""
        product = self.products[idx]
        self._clear_edit_panel()
        f = self.edit_scroll_frame
        row = 0

        # ── 中文标题（只读）──
        tk.Label(f, text="Chinese Title:", font=("Arial", 10, "bold")).grid(row=row, column=0, sticky="w", padx=8, pady=4)
        tk.Label(f, text=product["title_cn"][:60], font=("Arial", 10), fg="#555", wraplength=500, justify="left").grid(
            row=row, column=1, sticky="w", padx=8, pady=4)
        row += 1

        # ── 英文标题（可编辑 + 翻译按钮）──
        tk.Label(f, text="English Title:", font=("Arial", 10, "bold")).grid(row=row, column=0, sticky="nw", padx=8, pady=4)
        title_frame = tk.Frame(f)
        title_frame.grid(row=row, column=1, sticky="ew", padx=8, pady=4)
        title_entry = tk.Entry(title_frame, font=("Arial", 11), width=70)
        title_entry.pack(side="left", fill="x", expand=True)
        title_entry.insert(0, product.get("title_en", ""))
        tk.Button(title_frame, text="Translate", command=lambda: self._translate_title(idx, title_entry),
                  font=("Arial", 9), padx=6).pack(side="left", padx=4)
        self._edit_fields["title_en"] = title_entry
        row += 1

        # ── 价格 ──
        tk.Label(f, text="Price ($):", font=("Arial", 10, "bold")).grid(row=row, column=0, sticky="w", padx=8, pady=4)
        price_entry = tk.Entry(f, font=("Arial", 11), width=15)
        price_entry.grid(row=row, column=1, sticky="w", padx=8, pady=4)
        price_entry.insert(0, product.get("price", ""))
        self._edit_fields["price"] = price_entry
        row += 1

        # ── 分类 ──
        tk.Label(f, text="Category:", font=("Arial", 10, "bold")).grid(row=row, column=0, sticky="w", padx=8, pady=4)
        cat_frame = tk.Frame(f)
        cat_frame.grid(row=row, column=1, sticky="w", padx=8, pady=4)
        self.cat_combo = ttk.Combobox(cat_frame, state="readonly", width=40, font=("Arial", 10))
        self.cat_combo.pack(side="left")
        if self.categories:
            cat_names = [f"{c['name']} ({c['count']})" for c in self.categories]
            self.cat_combo["values"] = cat_names
            # 尝试自动匹配
            self._auto_select_category(idx)
        row += 1

        # ── 状态 ──
        tk.Label(f, text="Status:", font=("Arial", 10, "bold")).grid(row=row, column=0, sticky="w", padx=8, pady=4)
        status_frame = tk.Frame(f)
        status_frame.grid(row=row, column=1, sticky="w", padx=8, pady=4)
        self.status_var = tk.StringVar(value=product.get("status", "draft"))
        tk.Radiobutton(status_frame, text="Draft", variable=self.status_var, value="draft",
                       font=("Arial", 10)).pack(side="left", padx=4)
        tk.Radiobutton(status_frame, text="Publish", variable=self.status_var, value="publish",
                       font=("Arial", 10)).pack(side="left", padx=4)
        row += 1

        # ── 简短描述 ──
        tk.Label(f, text="Short Description:", font=("Arial", 10, "bold")).grid(row=row, column=0, sticky="nw", padx=8, pady=4)
        sd_frame = tk.Frame(f)
        sd_frame.grid(row=row, column=1, sticky="ew", padx=8, pady=4)
        sd_text = scrolledtext.ScrolledText(sd_frame, width=70, height=4, font=("Arial", 10), wrap="word")
        sd_text.pack(side="left", fill="x", expand=True)
        sd = product.get("short_desc", "")
        if not sd:
            sd = generate_short_description(product["attributes"], product["title_cn"])
            product["short_desc"] = sd
        sd_text.insert("1.0", sd)
        tk.Button(sd_frame, text="Translate", command=lambda: self._translate_short_desc(idx, sd_text),
                  font=("Arial", 9), padx=6).pack(side="left", padx=4)
        self._edit_fields["short_desc"] = sd_text
        row += 1

        # ── 属性参数（只读展示）──
        attrs = product.get("attributes", {})
        if attrs:
            tk.Label(f, text="Attributes:", font=("Arial", 10, "bold")).grid(row=row, column=0, sticky="nw", padx=8, pady=4)
            attr_text = "\n".join(f"{k}: {v[:80]}" for k, v in attrs.items() if k != "颜色分类")
            tk.Label(f, text=attr_text, font=("Arial", 9), fg="#666", justify="left", wraplength=500).grid(
                row=row, column=1, sticky="w", padx=8, pady=4)
            row += 1

        # ── SKU 选项 ──
        sku_names = product.get("sku_names", [])
        if sku_names:
            tk.Label(f, text=f"SKU Styles ({len(sku_names)}):", font=("Arial", 10, "bold")).grid(
                row=row, column=0, sticky="nw", padx=8, pady=4)
            sku_text = "\n".join(f"• {en}" if en else f"• {cn}" for cn, _, en in sku_names[:15])
            if len(sku_names) > 15:
                sku_text += f"\n... and {len(sku_names) - 15} more"
            tk.Label(f, text=sku_text, font=("Arial", 9), fg="#555", justify="left", wraplength=500).grid(
                row=row, column=1, sticky="w", padx=8, pady=4)
            row += 1

        # ── 图片预览 ──
        tk.Label(f, text="Images:", font=("Arial", 10, "bold")).grid(row=row, column=0, sticky="nw", padx=8, pady=4)
        img_frame = tk.Frame(f)
        img_frame.grid(row=row, column=1, sticky="ew", padx=8, pady=4)

        all_images = product.get("main_images", []) + product.get("desc_images", [])[:5] + product.get("sku_images", [])[:5]
        if all_images:
            self._show_image_grid(img_frame, all_images)
        else:
            tk.Label(img_frame, text="No images found", fg="#999").pack()
        row += 1

        # ── 保存按钮 ──
        tk.Button(f, text="Save Changes", command=lambda: self._save_changes(idx),
                  font=("Arial", 11, "bold"), padx=14, bg="#2196F3", fg="white").grid(
            row=row, column=1, sticky="w", padx=8, pady=10)

    def _show_image_grid(self, parent, image_paths):
        """显示图片缩略图网格。"""
        canvas = tk.Canvas(parent, highlightthickness=0, width=550, height=300)
        vsb = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=vsb.set)
        canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        cols = 5
        for i, img_path in enumerate(image_paths):
            r, c = divmod(i, cols)
            try:
                img = Image.open(img_path)
                img.thumbnail((100, 100))
                photo = ImageTk.PhotoImage(img)
                self._image_refs.append(photo)
                lbl = tk.Label(inner, image=photo)
                lbl.grid(row=r, column=c, padx=2, pady=2)
                # 标记类型
                fname = os.path.basename(img_path)
                if fname.startswith("main_"):
                    tag = "Main"
                elif fname.startswith("desc_"):
                    tag = "Desc"
                elif "sku" in fname:
                    tag = "SKU"
                else:
                    tag = ""
                if tag:
                    tk.Label(inner, text=tag, font=("Arial", 7), fg="#888").grid(row=r + 1, column=c)
            except Exception:
                pass

    def _auto_select_category(self, idx):
        """根据标题关键词自动选择分类。"""
        product = self.products[idx]
        title = product["title_cn"] + " " + product.get("title_en", "")
        title_lower = title.lower()

        # 关键词 → 分类 slug 映射
        keyword_map = {
            "bracelets": ["手链", "手串", "bracelet", "手镯"],
            "necklaces-pendants": ["项链", "吊坠", "necklace", "pendant", "锁骨链"],
            "rings": ["戒指", "ring", "指环"],
            "earings": ["耳钉", "耳环", "earring"],
            "sacred-adornments": ["唐卡", "护身符", "thangka", "amulet", "财神", "度母", "观音"],
            "car-charms": ["汽车", "车挂", "车载", "car"],
            "bead-strands": ["佛珠", "念珠", "mala", "bead", "108"],
            "spiritual-intentions": ["水晶", "crystal", "石英"],
            "protection": ["金刚杵", "降魔杵", "vajra", "protection"],
        }

        for slug, keywords in keyword_map.items():
            for kw in keywords:
                if kw in title_lower:
                    # 找到匹配的分类
                    for i, cat in enumerate(self.categories):
                        if cat["slug"] == slug:
                            self.cat_combo.current(i)
                            product["category_id"] = cat["id"]
                            product["category_name"] = cat["name"]
                            return

        # 默认选第一个非 Uncategorized 分类
        for i, cat in enumerate(self.categories):
            if cat["slug"] != "uncategorized":
                self.cat_combo.current(i)
                product["category_id"] = cat["id"]
                product["category_name"] = cat["name"]
                return

    def _save_changes(self, idx):
        """保存编辑内容到 product dict。"""
        product = self.products[idx]
        if "title_en" in self._edit_fields:
            product["title_en"] = self._edit_fields["title_en"].get().strip()
        if "price" in self._edit_fields:
            product["price"] = self._edit_fields["price"].get().strip()
        if "short_desc" in self._edit_fields:
            product["short_desc"] = self._edit_fields["short_desc"].get("1.0", "end-1c").strip()
        if hasattr(self, "status_var"):
            product["status"] = self.status_var.get()
        if hasattr(self, "cat_combo") and self.categories:
            sel = self.cat_combo.current()
            if sel >= 0:
                product["category_id"] = self.categories[sel]["id"]
                product["category_name"] = self.categories[sel]["name"]

        # 更新列表显示
        self._refresh_tree_item(idx)
        messagebox.showinfo("Saved", f"Changes saved for: {product.get('title_en') or product['title_cn']}")

    def _refresh_tree_item(self, idx):
        """刷新 Treeview 中某个商品的状态。"""
        children = self.product_tree.get_children()
        if idx < len(children):
            item = children[idx]
            product = self.products[idx]
            status_text = {
                "pending": "⏳",
                "uploading": "⬆",
                "uploaded": "✅",
                "failed": "❌"
            }.get(product["upload_status"], "?")
            self.product_tree.item(item, values=(idx + 1, product["title_cn"][:50], product.get("created_time", ""), status_text, product.get("price", "")))

    def _scan_products(self):
        """扫描商品。"""
        self.products = scan_taobao_products()
        self._refresh_product_list()
        self.progress_label.config(text=f"{len(self.products)} products found")

    def _refresh_product_list(self):
        """按当前排序方向刷新 Treeview 中所有商品。"""
        self.products.sort(key=lambda p: p.get("created_time", ""), reverse=self.sort_descending)
        self.product_tree.delete(*self.product_tree.get_children())
        for i, prod in enumerate(self.products):
            status_text = {
                "pending": "⏳",
                "uploading": "⬆",
                "uploaded": "✅",
                "failed": "❌"
            }.get(prod.get("upload_status", "pending"), "?")
            self.product_tree.insert("", "end", tags=(str(i),),
                                     values=(i + 1, prod["title_cn"][:50], prod.get("created_time", ""), status_text, prod.get("price", "")))

    def _toggle_sort(self):
        """切换时间排序方向并刷新列表。"""
        self.sort_descending = not self.sort_descending
        self.sort_btn.config(text="↓ Newest" if self.sort_descending else "↑ Oldest")
        self._refresh_product_list()

    def _translate_title(self, idx, entry_widget):
        """翻译单个标题。"""
        product = self.products[idx]
        entry_widget.config(state="disabled")
        entry_widget.delete(0, "end")
        entry_widget.insert(0, "Translating...")

        def _bg():
            result = translate_text(product["title_cn"], self.config)
            self.win.after(0, lambda: self._on_title_translated(idx, entry_widget, result))

        threading.Thread(target=_bg, daemon=True).start()

    def _on_title_translated(self, idx, entry_widget, result):
        entry_widget.config(state="normal")
        entry_widget.delete(0, "end")
        entry_widget.insert(0, result)
        self.products[idx]["title_en"] = result

    def _translate_short_desc(self, idx, text_widget):
        """翻译简短描述。"""
        current = text_widget.get("1.0", "end-1c").strip()
        if not current:
            return
        text_widget.delete("1.0", "end")
        text_widget.insert("1.0", "Translating...")

        def _bg():
            result = translate_text(current, self.config)
            self.win.after(0, lambda: self._on_sd_translated(text_widget, result))

        threading.Thread(target=_bg, daemon=True).start()

    def _on_sd_translated(self, text_widget, result):
        text_widget.delete("1.0", "end")
        text_widget.insert("1.0", result)

    def _auto_translate_all(self):
        """批量翻译所有未翻译的标题。"""
        to_translate = [(i, p) for i, p in enumerate(self.products) if not p.get("title_en")]
        if not to_translate:
            messagebox.showinfo("Translate", "All titles are already translated.")
            return

        self.progress["maximum"] = len(to_translate)
        self.progress["value"] = 0

        def _bg():
            for done, (idx, product) in enumerate(to_translate):
                result = translate_text(product["title_cn"], self.config)
                product["title_en"] = result
                self.win.after(0, lambda d=done + 1: self._update_translate_progress(d, len(to_translate)))
            self.win.after(0, lambda: self.progress_label.config(text=f"Translated {len(to_translate)} titles"))

        threading.Thread(target=_bg, daemon=True).start()

    def _update_translate_progress(self, done, total):
        self.progress["value"] = done
        self.progress_label.config(text=f"Translating... {done}/{total}")

    def _upload_selected(self):
        """上传选中的商品。"""
        if self.selected_index is None:
            messagebox.showwarning("Upload", "Please select a product first.")
            return

        product = self.products[self.selected_index]

        # 验证必填字段
        if not product.get("title_en") and not product.get("title_cn"):
            messagebox.showwarning("Upload", "Product title is empty.")
            return
        if not product.get("price"):
            messagebox.showwarning("Upload", "Price is required.")
            return

        # 保存当前编辑
        self._save_changes(self.selected_index)

        # 确认
        answer = messagebox.askyesno(
            "Confirm Upload",
            f"Upload this product?\n\n"
            f"Title: {product.get('title_en') or product['title_cn']}\n"
            f"Price: ${product.get('price')}\n"
            f"Category: {product.get('category_name', 'N/A')}\n"
            f"Status: {product.get('status', 'draft')}\n"
            f"Images: {len(product.get('main_images', [])) + len(product.get('desc_images', []))}"
        )
        if not answer:
            return

        # 后台上传
        def _bg():
            self._do_upload(self.selected_index)
            self.win.after(0, lambda: self.progress_label.config(text="Upload complete"))

        threading.Thread(target=_bg, daemon=True).start()

    def _do_upload(self, idx):
        """执行上传。"""
        product = self.products[idx]
        self.win.after(0, lambda: self._set_upload_status(idx, "uploading"))

        # 1. 上传图片
        all_images = product.get("main_images", []) + product.get("desc_images", [])[:10] + product.get("sku_images", [])[:5]
        image_ids = []
        total_imgs = len(all_images)

        for i, img_path in enumerate(all_images):
            self.win.after(0, lambda i=i, t=total_imgs: self.progress_label.config(
                text=f"Uploading image {i+1}/{t}..."))
            result = self.wc_client.upload_image(img_path)
            if result:
                image_ids.append(result)
            time.sleep(0.3)  # 避免服务器过载

        # 2. 构建商品数据
        self.win.after(0, lambda: self.progress_label.config(text="Creating product..."))
        payload = build_product_payload(product, image_ids)

        # 3. 创建商品
        success, result = self.wc_client.create_product(payload)

        if success:
            product["upload_status"] = "uploaded"
            product["upload_id"] = result
            self.win.after(0, lambda: self._set_upload_status(idx, "uploaded"))
            self.win.after(0, lambda: messagebox.showinfo(
                "Success",
                f"Product uploaded successfully!\n\n"
                f"Title: {product.get('title_en') or product['title_cn']}\n"
                f"Product ID: {result}\n"
                f"View: {self.wc_client.base_url}/?p={result}"
            ))
        else:
            product["upload_status"] = "failed"
            self.win.after(0, lambda: self._set_upload_status(idx, "failed"))
            self.win.after(0, lambda: messagebox.showerror("Upload Failed", str(result)))

    def _set_upload_status(self, idx, status):
        self.products[idx]["upload_status"] = status
        self._refresh_tree_item(idx)
        if status == "uploading":
            self.progress_label.config(text="Uploading...")
            self.progress["value"] = 0
            self.progress["maximum"] = 100
        elif status == "uploaded":
            self.progress["value"] = 100
