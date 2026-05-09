# 智能红外遥控器系统

基于树莓派的 Web 红外遥控器，支持信号学习、多遥控器管理、按键布局自定义、定时控制和预设品牌遥控器。

---

## 硬件要求

| 元件 | 型号 | 用途 |
|------|------|------|
| 红外接收管 | HS0038B | 接收 38kHz 红外信号 |
| 红外发射管 | TSAL6200 | 发射红外信号 |
| NPN 三极管 | 2N2222A / BC337 / S8050 | 驱动发射管（GPIO 电流不足） |
| 限流电阻 | 270Ω（Base）+ 33Ω 0.5W（集电极） | 保护电路 |
| 旁路电容 | 100nF | HS0038B VCC 滤波 |

### 接线图

```
树莓派引脚            元器件
──────────            ──────
Pin 1  (3.3V) ──[100nF]──┬── HS0038B Pin3 (VCC)
Pin 6  (GND)  ───────────┴── HS0038B Pin2 (GND)
GPIO18 Pin 12 ──────────────  HS0038B Pin1 (OUT)   ← 红外接收

GPIO17 Pin 11 ──[270Ω]──── 2N2222A Base
                2N2222A Emitter ──── GND (Pin 6)
                2N2222A Collector ── TSAL6200 阴极（短脚）
                TSAL6200 阳极（长脚）──[33Ω 0.5W]──── 5V (Pin 2)
```

> **注意**：HS0038B 必须接 3.3V，接 5V 会因输出电压超出 GPIO 耐压而损坏树莓派。

---

## 软件依赖

- Python 3.13+
- [uv](https://github.com/astral-sh/uv)（包管理）
- LIRC 0.10+（系统包）

---

## 安装与配置

### 1. 安装 LIRC

```bash
sudo apt update
sudo apt install lirc
```

### 2. 启用 GPIO 覆盖层

编辑 `/boot/firmware/config.txt`，在 `[all]` 段末尾添加：

```ini
dtoverlay=gpio-ir,gpio_pin=18
dtoverlay=gpio-ir-tx,gpio_pin=17
```

### 3. 配置 LIRC

编辑 `/etc/lirc/lirc_options.conf`：

```ini
driver = default
device = /dev/lirc0
```

将项目的 LIRC 配置目录软链到系统目录：

```bash
sudo ln -sf /home/limh24/IR_RC/data/lircd_configs /etc/lirc/lircd.conf.d/ir_rc
```

### 4. 重启树莓派

```bash
sudo reboot
```

重启后验证设备节点：

```bash
ls /dev/lirc*
# 应看到 /dev/lirc0（RX）和 /dev/lirc1（TX）
```

测试接收（对准实体遥控器按任意键，终端应出现数字输出）：

```bash
mode2 -m -d /dev/lirc0
```

### 5. 安装 Python 依赖

```bash
cd /home/limh24/IR_RC
uv sync
```

---

## 启动

```bash
uv run python app.py
```

浏览器访问：`http://<树莓派IP>:5000`

### 开机自启（可选）

创建 systemd 服务 `/etc/systemd/system/ir-rc.service`：

```ini
[Unit]
Description=IR Remote Controller
After=network.target lircd.service

[Service]
WorkingDirectory=/home/limh24/IR_RC
ExecStart=/home/limh24/IR_RC/.venv/bin/python app.py
Restart=on-failure
User=limh24

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now ir-rc
```

---

## 功能说明

### 控制
点击虚拟遥控器按键直接发送 IR 信号。按键支持自定义颜色，面板按行列网格排布。

### 学习
1. 填写按键标识（英文，如 `power`）和显示标签（如 `电源`）
2. 点击「开始学习」
3. 将实体遥控器对准接收管，按下目标按键
4. 页面实时反馈捕获状态，成功后自动保存并显示在控制面板

### 定时
使用标准 5 字段 Cron 表达式设置定时任务，到时自动发送指定按键信号。

```
格式：分 时 日 月 周
示例：0 22 * * *   → 每晚 22:00
      30 7 * * 1-5 → 工作日早上 7:30
```

### 预设遥控器
内置以下预设，可直接加载使用：

| 文件 | 遥控器 | 按键数 |
|------|--------|--------|
| `samsung_tv.json` | Samsung 三星电视 | 10 |
| `lg_tv.json` | LG 电视 | 10 |
| `sony_tv.json` | Sony 索尼电视 | 10 |
| `panasonic_tv.json` | Panasonic 松下电视 | 10 |
| `mitsubishi_ac.json` | 三菱空调 | 10 |

### 导入 / 导出
- **导出**：将当前遥控器的按键布局和 IR 信号保存为 JSON 文件
- **导入**：从 JSON 文件恢复遥控器配置，支持跨设备迁移

---

## 项目结构

```
IR_RC/
├── app.py                # Flask 主应用，所有 API 路由
├── config.py             # 全局配置（GPIO 引脚、路径等）
├── database.py           # SQLite CRUD
├── ir_controller.py      # mode2 信号学习 + irsend 发送 + lircd.conf 管理
├── scheduler.py          # APScheduler 定时任务
├── requirements.txt
├── pyproject.toml
├── data/
│   ├── remotes.db        # SQLite 数据库
│   └── lircd_configs/    # 每个遥控器对应一个 .lircd.conf
├── presets/              # 预设遥控器 JSON
└── static/
    ├── index.html        # 单页应用
    ├── style.css
    └── app.js
```

---

## API 速览

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/api/remotes` | 遥控器列表 |
| POST | `/api/remotes` | 新建遥控器 |
| DELETE | `/api/remotes/<id>` | 删除遥控器 |
| GET | `/api/remotes/<id>/buttons` | 按键列表 |
| POST | `/api/remotes/<id>/buttons` | 添加按键 |
| PUT | `/api/buttons/<id>` | 更新按键 |
| DELETE | `/api/buttons/<id>` | 删除按键 |
| POST | `/api/buttons/<id>/send` | 发送 IR 命令 |
| POST | `/api/remotes/<id>/learn` | 学习信号（SSE 流） |
| GET | `/api/remotes/<id>/export` | 导出 JSON |
| POST | `/api/remotes/import` | 导入 JSON |
| GET | `/api/presets` | 预设列表 |
| POST | `/api/presets/<name>/load` | 加载预设 |
| GET | `/api/schedules` | 定时任务列表 |
| POST | `/api/schedules` | 创建定时任务 |
| PUT | `/api/schedules/<id>` | 更新/启停定时任务 |
| DELETE | `/api/schedules/<id>` | 删除定时任务 |
