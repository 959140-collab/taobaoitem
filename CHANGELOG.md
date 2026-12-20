# 变更日志 (CHANGELOG)

> 所有代码改动都记录在此文件中。每条记录包含：时间、地理位置、改动文件、改动内容、原因。

---

## 2026-07-28 多伦多 — 项目重构（P0~P3 全量修复）

### 新增文件

#### `requirements.txt`
- **时间**: 2026-07-28 00:20 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `requirements.txt`（新建）
- **改动**: 创建 Python 依赖清单，列出 playwright、Pillow、pytesseract、alibabacloud-alimt20181012、requests、urllib3、playwright-stealth、tkinterdnd2、opencv-python 等
- **原因**: 项目无依赖文件，换机器无法部署

#### `translator.py`
- **时间**: 2026-07-28 00:25 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `translator.py`（新建）
- **改动**: 提取阿里云电商翻译 API 公共模块，包含 `translate_text()` 和 `translate_batch()`
- **原因**: `main.py` 和 `woo_uploader.py` 各有一份完全相同的 SDK 调用逻辑，改一处忘另一处

---

### `config.json` 改动

#### SSH 凭证外置
- **时间**: 2026-07-28 00:22 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `config.json` 新增 `"ssh"` 段
- **改动**:
  ```json
  "ssh": {
    "host": "50.6.245.114",
    "user": "olylgjmy",
    "wp_path": "~/public_html/website_87abd525"
  }
  ```
- **原因**: 原先 SSH_HOST/SSH_USER/WP_PATH 硬编码在 `woo_uploader.py` 源码中，提交到 Git 会泄露服务器信息

---

### `woo_uploader.py` 改动

#### 1. SSH 凭证从硬编码改为读取 config.json
- **时间**: 2026-07-28 00:22 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `woo_uploader.py` 约 L289-291
- **改动**: 删除硬编码常量，改为 `config["ssh"]` 读取，新增 `SSH_OPTS` 列表复用
- **原因**: P0 安全问题，凭证不应出现在源码中

#### 2. StrictHostKeyChecking=no → accept-new
- **时间**: 2026-07-28 00:23 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `woo_uploader.py` SCP 上传(~L310)、SSH wp-cli(~L325)、SSH 清理(~L335)、SSH 获取 URL(~L345) — 共 4 处
- **改动**: `-o StrictHostKeyChecking=no` → `-o StrictHostKeyChecking=accept-new`
- **原因**: `no` 完全禁用主机密钥验证，存在中间人攻击风险；`accept-new` 首次自动接受，后续变更会拒绝

#### 3. 删除重复翻译函数，改为 import
- **时间**: 2026-07-28 00:26 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `woo_uploader.py` 原 L242-281
- **改动**: 删除 `translate_text` + `translate_batch`，替换为 `from translator import translate_text, translate_batch`
- **原因**: 翻译逻辑已提取到 `translator.py` 公共模块

#### 4. _load_config 添加异常处理
- **时间**: 2026-07-28 00:30 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `woo_uploader.py` `_load_config` 方法
- **改动**: 包裹 `json.load` 添加 `except Exception`，打印错误而非静默失败
- **原因**: 原先 bare except 吞掉配置读取错误

#### 5. SSH 配置缺失安全跳过
- **时间**: 2026-07-28 00:30 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `woo_uploader.py` `SSHImageUploader.upload_image` 方法开头
- **改动**: 添加 SSH 配置缺失检查，返回 None 并打印警告
- **原因**: 防止 config.json 无 ssh 段时直接崩溃

---

### `main.py` 改动

#### 1. _translate_batch 改为调用公共模块
- **时间**: 2026-07-28 00:26 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `main.py` 原 L955-971
- **改动**: 删除 15 行重复 SDK 调用，替换为 `from translator import translate_batch` 并调用
- **原因**: 翻译逻辑已统一到 `translator.py`

#### 2. 修复 11 处 bare except
- **时间**: 2026-07-28 00:32 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `main.py` 多处 — 清理临时文件(L355/L397/L411)、剪贴板读取(L698/L704)、图片处理(L889/L936)、翻译(L977)、GUI 操作(L1043/L1105/L1163/L1203/L1298)
- **改动**: `except:` → `except Exception:`，关键位置增加 `app_logger._write('ERROR', ...)` 日志
- **原因**: bare `except: pass` 吞掉所有异常（包括 KeyboardInterrupt），出 bug 无从排查

#### 3. _parse_txt 异常处理修复
- **时间**: 2026-07-28 00:33 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `main.py` `_parse_txt` 方法末尾
- **改动**: `except: return []` → `except Exception as e: ... return []`，增加错误日志
- **原因**: 静默吞掉解析错误

#### 4. _add_label 增加日志
- **时间**: 2026-07-28 00:34 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `main.py` `_add_label` 方法
- **改动**: `except Exception: pass` → 记录错误到日志
- **原因**: 图片贴标失败时应有记录

#### 5. _process_images 增加日志
- **时间**: 2026-07-28 00:34 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `main.py` `_process_images` 方法
- **改动**: 内层 `except Exception: pass` → 记录错误日志
- **原因**: 图片批量处理失败时应有记录

#### 6. _show_preview 增加日志
- **时间**: 2026-07-28 00:34 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `main.py` `_show_preview` 方法末尾
- **改动**: `except Exception: pass` → 记录错误日志
- **原因**: 预览窗口打开失败时应有记录

#### 7. 浏览器资源泄漏修复
- **时间**: 2026-07-28 00:35 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `main.py` `ScraperThread.run` 方法（原约 L177）
- **改动**: `browser.close()` 从直接调用改为 `try/finally` 包裹整个循环，确保异常时也关闭浏览器
- **原因**: process_item 抛异常后 break，browser.close() 可能被跳过导致进程泄漏

#### 8. 删除重复函数 system_beep
- **时间**: 2026-07-28 00:37 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `main.py` 原 L102-130
- **改动**: 删除 `system_beep()`，调用处改为 `play_sound(success=True)`
- **原因**: 两个函数功能几乎相同，`system_beep` 只被调用一次

#### 9. 修复 AppLogger._lock 奇怪三元
- **时间**: 2026-07-28 00:37 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `main.py` `AppLogger` 类定义处（原 L72）
- **改动**: `_lock = threading.Lock() if False else __import__('threading').Lock()` → `_lock = threading.Lock()`
- **原因**: `if False` 分支永远不执行，代码冗余且可读性差

#### 10. 改善 lambda 滥用 — translate_all
- **时间**: 2026-07-28 00:38 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `main.py` `ImageLabelWindow.translate_all` 方法（原约 L740）
- **改动**: lambda 列表推导 `[e.delete(0,"end"), e.insert(0,"正在翻译...")]` → 提取为具名函数 `_set_entry()`
- **原因**: 用列表推导做副作用，可读性差

#### 11. 改善 lambda 滥用 — _single_trans
- **时间**: 2026-07-28 00:39 EDT
- **位置**: 多伦多 (Toronto, Canada)
- **文件**: `main.py` `ImageLabelWindow._single_trans` 方法（原约 L924）
- **改动**: walrus + lambda 列表推导 → 提取为具名函数 `_do_single()`
- **原因**: 同上，可读性差

---

## 2026-07-28 多伦多 — 商品列表增加序号列

#### WooCommerce 上传器商品列表新增 # 列
- **时间**: 2026-07-28 00:54 EDT
- **位置**: 多伦多 (Toronto, Ontario, CA)
- **文件**: `woo_uploader.py` `WooUploaderWindow._build_ui` / `_refresh_tree_item` / `_scan_products`
- **改动**:
  - `product_tree` 列从 `("status", "price")` 改为 `("no", "product", "status", "price")`
  - `show="tree headings"` 改为 `show="headings"`，新增 `#` 序号列
  - `#` 列宽 30、居中；Product 列宽从 240 调整为 210
  - `_scan_products` 插入时 `values=(i+1, title, "⏳", "")`
  - `_refresh_tree_item` 刷新时同步写入序号和标题
- **原因**: 用户希望在商品列表前显示序号，方便定位和核对

---

## 2026-07-28 多伦多 — 新增生成时间列 + 状态列收窄

#### 商品列表新增 Generated 列、Status 列缩窄
- **时间**: 2026-07-28 01:16 EDT
- **位置**: 多伦多 (Toronto, Ontario, CA)
- **文件**: `woo_uploader.py` — `parse_product_folder` / `WooUploaderWindow._build_ui` / `_scan_products` / `_refresh_tree_item`
- **改动**:
  - `parse_product_folder` 新增 `"created_time"` 字段，取文件夹 `os.path.getmtime()` 格式化为 `YYYY-MM-DD HH:MM`
  - 新增 `from datetime import datetime` 导入
  - Treeview 新增 `"time"` 列（heading 显示 "Generated"），宽 105，居中
  - `"status"` 列宽从 70 缩到 32，heading 从 "Status" 改为 "St" 节省空间
  - `"product"` 列宽从 210 调到 195 为时间列让路
  - `_scan_products` / `_refresh_tree_item` 的 values 同步写入 `created_time`
- **原因**: 用户需要看到每个产品文件夹的生成时间；状态列只需显示一个 emoji，70px 太宽浪费空间

---

## 2026-07-28 多伦多 — 默认时间倒序 + 排序切换按钮

#### 商品列表默认按生成时间倒序，新增 ↑↓ 排序切换按钮
- **时间**: 2026-07-28 01:33 EDT
- **位置**: 多伦多 (Toronto, Ontario, CA)
- **文件**: `woo_uploader.py` — `scan_taobao_products` / `WooUploaderWindow.__init__` / `_build_ui` / `_scan_products`
- **改动**:
  - `scan_taobao_products` 末尾增加 `products.sort(key=created_time, reverse=True)`，默认最新在前
  - `__init__` 新增 `self.sort_descending = True` 状态
  - 列表标题栏从单标签改为 Frame：左侧 "Scanned Products" + 右侧 "↓ Newest" / "↑ Oldest" 按钮
  - 新增 `_toggle_sort` 方法：切换 `sort_descending` 并刷新列表
  - 新增 `_refresh_product_list` 方法：按当前排序方向重排 `self.products`、清空并重建 Treeview，刷新时保留各行的 status 状态
- **原因**: 用户希望最新抓取的商品排在最前面，同时可自由切换正序/倒序

---

## 2026-07-28 多伦多 — 列宽可拖动 + 面板分割线可拖动

#### 所有列宽支持鼠标拖动，左/右面板宽度可拖动调整
- **时间**: 2026-07-28 01:39 EDT
- **位置**: 多伦多 (Toronto, Ontario, CA)
- **文件**: `woo_uploader.py` — `WooUploaderWindow.__init__` / `_build_ui` / 新增 4 个方法
- **改动**:
  - 主体布局 `tk.Frame` → `tk.PanedWindow(orient="horizontal", sashwidth=5)`，左右面板中间出现可拖动分割线
  - 左侧列表默认宽度从 380 增加到 480，最小宽度 250；右侧最小宽度 350
  - 新增 `_on_col_resize_cursor`：鼠标悬停在列分隔线上时切换为 ↔ 光标
  - 新增 `_on_col_resize_start/move/end`：检测 `identify_region("separator")`，按下拖动调整列宽，最小 18px
  - `_resize_col` / `_resize_start_x` / `_resize_start_width` 状态变量在 `__init__` 中初始化
- **原因**: 用户需要自由调整栏目宽度和面板比例以适应不同长度的商品标题

---

## 2026-07-28 多伦多 — 修复点击行选择失效问题

#### 移除 `<ButtonPress-1>` 绑定，改用 Motion 预检测分隔线
- **时间**: 2026-07-28 01:42 EDT
- **位置**: 多伦多 (Toronto, Ontario, CA)
- **文件**: `woo_uploader.py` — 列宽拖动事件绑定与方法重写
- **改动**:
  - 移除 `self.product_tree.bind("<ButtonPress-1>", ...)` — 该绑定拦截了 Treeview 的行选择事件
  - 列宽拖动改为由 `<Motion>` 预检测分隔线（缓存 `_potential_col`），`<B1-Motion>` 首次触发时拉取缓存的 col 开始拖动
  - `_on_col_resize_cursor` 增加 `_potential_col` 缓存逻辑
  - `_on_col_resize_move` 增加"拖动开始"判断：`_resize_col is None and _potential_col` 时初始化拖动
  - `_on_col_resize_end` 增加清理 `_potential_col = None`
  - 删除不再需要的 `_on_col_resize_start` 方法
- **原因**: 点击产品行后右侧编辑面板无响应，点击事件被列宽绑定的 `<ButtonPress-1>` 拦截

---

## 2026-07-28 多伦多 — 抓取前判断商品是否已存在

#### process_item 新增 _check_duplicate 重复检测
- **时间**: 2026-07-28 23:28 EDT
- **位置**: 多伦多 (Toronto, Ontario, CA)
- **文件**: `main.py` — `TaobaoScraper._check_duplicate` / `process_item` / `poll_queue`
- **改动**:
  - 新增 `_check_duplicate(item_id)` 方法：扫描 `base_dir` 下是否有以 `{item_id}_` 开头的文件夹，有则返回文件夹名
  - `process_item` 中提取 `item_id` 后立即调用 `_check_duplicate`，如存在则通过 `log_queue` 向 GUI 线程发送 `ASK_DUPLICATE` 消息
  - `poll_queue` 新增 `ASK_DUPLICATE` 处理器：弹出 `messagebox.askyesno` 询问用户「覆盖」还是「跳过」
  - 选择覆盖：`shutil.rmtree` 删除旧文件夹后正常下载；选择跳过：`return` 结束当前商品处理
  - 使用 `threading.Event` + 列表容器实现跨线程同步等待用户选择
- **原因**: 避免重复抓取同一商品浪费时间和带宽

#### 将重复检测移至 page.goto 之前
- **时间**: 2026-07-28 23:57 EDT
- **位置**: 多伦多 (Toronto, Ontario, CA)
- **文件**: `main.py` — `TaobaoScraper.process_item`
- **改动**: 将 `item_id` 提取和 `_check_duplicate` 调用从 `page.goto()` 之后移到方法最开头，重复时 `return` 直接跳过，页面不再打开
- **原因**: 之前仍会先打开淘宝页面再检查重复，浪费时间和反爬等待

#### 跳过重复时自动返回输入页
- **时间**: 2026-07-28 23:58 EDT
- **位置**: 多伦多 (Toronto, Ontario, CA)
- **文件**: `main.py` — `process_item` / `poll_queue`
- **改动**: 用户选择「跳过」时，通过 `log_queue` 发送 `RETURN_TO_INPUT` 消息，`poll_queue` 收到后调用 `show_input_page()` 回到首页
- **原因**: 用户跳过后希望回到输入页面而非停留在进度页面