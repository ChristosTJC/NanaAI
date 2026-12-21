# 🌸 Cyber Nana OS - AI 数学少女养成系统

## 📖 项目简介

**Cyber Nana OS** 是一个基于 DeepSeek API 的智能 AI 对话系统，融合了 **Galgame 恋爱养成** 和 **数学教学辅导** 两大核心玩法。

### 核心特色
- 🎭 **动态人格系统**：AI "奈奈" 会根据好感度在三种人格间切换（冷淡 → 傲娇 → 魅魔恋人）
- 🧠 **长短期记忆**：结合内存队列和 MemOS 云端存储，实现上下文联想检索
- 📝 **自动日记生成**：每 10 条对话自动生成奈奈的日记摘要
- 🎨 **赛博朋克 UI**：粉色渐变背景 + 玻璃态气泡 + 数学公式实时渲染
- ⚡ **流式响应**：SSE 实时流式输出，打字机效果
- 🔒 **用户系统**：SQLite 数据库管理用户账号、好感度数据

---

## 🚀 快速开始

### 1️⃣ 环境要求
- **Python 3.8+**
- Windows 操作系统（脚本为 `.bat` 格式）
- 需要联网（调用 DeepSeek API）

### 2️⃣ 安装依赖

双击运行 `安装.bat`，脚本会自动完成：
```bash
# 创建虚拟环境
python -m venv env

# 安装所有依赖
pip install fastapi uvicorn openai pydantic requests MemoryOS streamlit pandas
```

### 3️⃣ 配置 API Key

编辑 `server.py`，填入你的密钥：
```python
DEEPSEEK_API_KEY = "sk-xxxxxxxxxxxxxxx"  # 必填
MEMOS_API_KEY = ""                        # 可选（用于长期记忆）
PROXY_PORT = ""                           # 可选（需要翻墙时填写代理端口）
```

> 💡 **获取 DeepSeek API Key**：访问 [https://platform.deepseek.com](https://platform.deepseek.com) 注册账号

### 4️⃣ 启动系统

双击运行 `一键启动.bat`，会自动：
1. 启动后端服务（端口 5050）
2. 启动前端服务（端口 8000）
3. 自动打开浏览器访问 `http://localhost:8000`

---

## 📁 项目结构

```
NanaAI/
├── server.py              # 后端核心（FastAPI + DeepSeek）
├── index.html             # 前端界面（单页面应用）
├── admin.py               # 数据库管理面板（Streamlit）
├── users.db               # SQLite 用户数据库（自动生成）
├── 安装.bat               # 依赖安装脚本
├── 一键启动.bat           # 服务启动脚本
├── 管理数据库.bat         # 管理面板启动脚本
└── readme.md              # 本文档
```

---

## 🎮 使用指南

### 用户操作流程

1. **注册/登录**：首次访问需要创建账号
2. **开始对话**：奈奈会根据当前好感度给出不同的欢迎语
3. **数学教学**：
   - ✅ 正确做法：问 "这道题怎么做？" → 奈奈会引导你思考
   - ❌ 错误做法：直接要答案 → 会被傲娇拒绝并扣好感度
4. **好感度系统**：
   - 认真思考 (+5~+10)
   - 夸奖奈奈 (+5)
   - 直接要答案 (-5~-10)
   - 态度粗鲁 (-10)

### 管理员操作

双击运行 `管理数据库.bat`，打开 Streamlit 管理面板：
- 查看所有用户数据
- 删除指定用户
- 查看好感度分布

---

## 🧠 核心技术实现

### 1. 好感度系统（State Machine）

```python
# 三阶段人格切换
if favorability < -50:
    # 冷淡/没耐心：称呼"笨蛋"，语气带刺
elif favorability < 100:
    # 傲娇/引导：称呼"欧尼酱"，拒绝直接给答案
else:
    # 恋人/依赖：称呼"Darling"，超级甜蜜撒娇
```

### 2. 记忆系统（三层架构）

| 层级 | 实现方式 | 容量 | 用途 |
|------|----------|------|------|
| 🔥 短期记忆 | 内存 deque | 20 条 | 当前对话上下文 |
| 🧊 长期记忆 | MemOS 云端 | 无限 | 历史对话检索 |
| 📝 日记摘要 | DeepSeek 总结 | 自动触发 | 每 10 条对话生成 |

### 3. 数学公式渲染

- **输入**：MathLive 可视化数学编辑器
- **渲染**：KaTeX + Marked.js
- **保护机制**：公式在 Markdown 解析前被占位符保护

```javascript
// 保护公式不被 Markdown 误解析
text.replace(/\$\$(.*?)\$\$/g, (match) => {
    return `MATHDISPLAY${index}END`;
});
```

---

## 🎨 UI 设计

### 配色方案
- **背景**：粉色渐变 (#FEE2F8 → #FCCBF1)
- **奈奈气泡**：纯白色（确保文字清晰）
- **用户气泡**：半透明玻璃蓝（backdrop-filter: blur）
- **强调色**：青蓝色 (#0891B2)

### 响应式设计
- 移动端自适应键盘
- 数学输入面板可展开/收起
- 聊天区域自动滚动到底部

---

## 📊 数据库设计

```sql
CREATE TABLE users (
    username TEXT PRIMARY KEY,          -- 用户名（唯一）
    password_hash TEXT,                 -- SHA256 密码哈希
    memos_user_id TEXT,                 -- MemOS 用户 ID
    current_conv_id TEXT,               -- 当前会话 ID
    favorability INTEGER DEFAULT 0      -- 好感度（-100~200）
);
```

---

## ⚙️ API 接口文档

### 1. 用户注册
```http
POST /api/register
Content-Type: application/json

{
    "username": "user123",
    "password": "pass123"
}
```

### 2. 用户登录
```http
POST /api/login
Content-Type: application/json

{
    "username": "user123",
    "password": "pass123"
}
```

### 3. 获取欢迎语
```http
POST /api/greet
Content-Type: application/json

{
    "userId": "user123"
}
```

### 4. 核心对话（流式响应）
```http
POST /chat
Content-Type: application/json

{
    "message": "这道题怎么做？",
    "userId": "user123"
}
```

**响应格式**：`text/event-stream`（SSE 流）

---

## 🔧 高级配置

### 代理设置（需要翻墙时）

```python
PROXY_PORT = "7890"  # 填入你的代理端口

# 脚本会自动设置环境变量
os.environ["HTTP_PROXY"] = f"http://127.0.0.1:{PROXY_PORT}"
os.environ["HTTPS_PROXY"] = f"http://127.0.0.1:{PROXY_PORT}"
```

### 自定义好感度变化规则

编辑 `server.py` 的 `system_prompt_content`，调整触发条件：

```python
# 示例：增加"解出题目"的奖励
if "答案是" in user_msg:
    # 判断是否真的思考了
    # 加更多分...
```

### 修改日记触发频率

```python
USER_MSG_COUNTS[uid] += 1
if USER_MSG_COUNTS[uid] % 10 == 0:  # 改成其他数字
    asyncio.create_task(...)
```

---

## 🐛 常见问题

### Q1: 启动后无法访问？
**A**: 检查防火墙是否屏蔽了 5050 和 8000 端口

### Q2: 数学公式显示乱码？
**A**: 确认 CDN 资源加载成功（需要联网）：
- KaTeX CSS/JS
- MathLive JS

### Q3: 好感度不更新？
**A**: 检查 `server.py` 中的正则表达式是否正确提取了好感度数值

### Q4: MemOS 连接失败？
**A**: 这是可选功能，不影响核心对话。如需启用：
1. 访问 [MemOS](https://memos.ai) 获取 API Key
2. 填入 `MEMOS_API_KEY`

---

## 🎯 开发路线图

- [x] 基础对话系统
- [x] 好感度三阶段人格
- [x] 数学公式渲染
- [x] 长短期记忆
- [ ] 语音对话支持
- [ ] 角色立绘系统
- [ ] 多角色切换
- [ ] CG 图片解锁

---

## 📜 许可范围

[MITNC-1.0（MIT + NO CLAUDE）](LICENSE-MITNC.txt) 仅适用于 ChristosTJC 独立创作并有权授权的新增代码和文档。不包括 [AInewton](https://github.com/DnepsMas/AInewton) 上游代码、图片或其他第三方内容。

请仅将完整项目用于学习交流。上述许可不授予完整项目的商用权；复用第三方内容需另行核实授权。

**使用的开源库**：
- FastAPI (MIT)
- OpenAI Python SDK (Apache 2.0)
- Streamlit (Apache 2.0)
- MathLive (MIT)
- KaTeX (MIT)

---

## 🙏 致谢

- DeepSeek：提供强大的 AI 模型
- MemOS：记忆云端存储
- MathLive：数学公式编辑器
- [DnepsMas/AInewton](https://github.com/DnepsMas/AInewton)：本项目在此基础上二次开发。
---

## 📧 联系方式

如有问题或建议，欢迎提交 Issue 或 Pull Request！

**祝你和奈奈玩得开心~ (≧∇≦)/**