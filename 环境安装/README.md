# 智膳 AI · 环境安装说明

本目录打包了运行本项目所需的两个 Windows 安装包，方便在其他电脑上离线配置环境。

## 文件

```text
python-3.11.9-amd64.exe     Python 3.11 运行环境
node-v24.22.0-x64.msi       Node.js 24（可选，仅重建前端时需要）
```

## 安装 Python（必须）

1. 双击 `python-3.11.9-amd64.exe`；
2. 勾选 **Add Python to PATH**；
3. 点击 **Install Now**，等待安装完成；
4. 安装后打开新的 PowerShell，确认：

```powershell
python --version
```

应显示：

```text
Python 3.11.9
```

## 安装 Node.js（可选）

前端已携带构建产物 `frontend/dist`，**不安装 Node.js 也可以启动后端并访问页面**。

只有需要重新构建前端时才安装：

```text
node-v24.22.0-x64.msi
```

安装后确认：

```powershell
node --version
```

## 启动项目

安装 Python 后，回到项目根目录，双击：

```text
start.bat
```

脚本会自动：

```text
创建 backend/.venv
安装 backend/requirements.txt
初始化数据库
启动后端
打开 http://127.0.0.1:8000
```

## 注意

- 首次启动需要联网安装 Python 依赖（pip）；
- 如果评委环境完全断网，需要额外准备 wheels 离线依赖目录；
- 本项目不包含任何 API Key，模型能力需要自行在 `.env` 中配置；
- 未配置模型 Key 时，本地 OCR、规则模式、知识库与演示数据仍可运行。
